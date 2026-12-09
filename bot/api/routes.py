import httpx
import asyncio
import logging
import re
from fastapi import APIRouter, Depends, HTTPException, Request, BackgroundTasks
from sqlalchemy.orm import Session
from datetime import datetime, timezone, timedelta

from bot.database import get_db, SessionLocal
from shared.push import notify_new_lead
from shared.schemas import ChatWebRequest, ChatResponse
from bot import crud
from bot.core import limites
from bot.bot_logic import BotLogic
from bot.core.config import settings
from bot.core.security import verify_webhook_signature
from shared.models import Contact, Conversation, Message

router = APIRouter()
bot = BotLogic()
logger = logging.getLogger(__name__)

LIMITE_MENSAJES = 20
MINUTOS_VENTANA = 3
MAX_CARACTERES = 1500
MENSAJE_SOLO_TEXTO = "Por ahora solo puedo leer mensajes de texto. ¿Me escribís tu consulta?"
MENSAJE_MUY_LARGO = f"Tu mensaje es muy largo. ¿Podés resumirlo en menos de {MAX_CARACTERES} caracteres?"
INACTIVIDAD_NUEVO_TEMA = timedelta(hours=24)
GRAPH_API_VERSION = "v26.0"
ANTIGUEDAD_RECUPERABLE = timedelta(minutes=10)
TIPOS_SIN_SOPORTE = {"audio", "image", "video", "document", "sticker", "location", "contacts"}

async def generar_respuesta(db: Session, conversation, mensaje: str, history: list, channel: str, webhook_phone: str = None) -> str:
    """Parte común de web y WhatsApp: consulta al modelo, guarda el contacto y la respuesta."""
    contacto = db.query(Contact).filter(Contact.conversation_id == conversation.id).first()
    datos_confirmados = {}
    if contacto:
        if contacto.name: datos_confirmados['nombre'] = contacto.name
        if contacto.email: datos_confirmados['email'] = contacto.email
        if contacto.phone: datos_confirmados['teléfono'] = contacto.phone

    db.commit()  # devuelve la conexión al pool mientras se espera al LLM

    bot_output = await bot.procesar(
        mensaje,
        history=history,
        channel=channel,
        datos_confirmados=datos_confirmados,
        webhook_phone=webhook_phone,
    )
    respuesta = bot_output.get("respuesta", "Hubo un error al procesar tu consulta.")
    extraido = bot_output.get("extracted_contact") or {}

    name, email, phone = extraido.get("name"), extraido.get("email"), extraido.get("phone")
    if name or email or phone:
        contact = crud.save_contact(
            db=db,
            conversation_id=conversation.id,
            name=name,
            email=email,
            phone=phone,
            confidence_score=extraido.get("extraction_confidence", 0.0)
        )
        if contact and (contact.email or contact.phone):
            era_nuevo = conversation.estado == "ABIERTA"
            crud.update_conversation_state(db, conversation.id, estado="CONTACTADA")
            conversation.estado = "CONTACTADA"
            if era_nuevo:
                logger.info("Nuevo lead por %s (conversación %s).", channel, conversation.id)
                notify_new_lead(db, SessionLocal, conversation, contact)

    crud.add_message(db, conversation.id, role="assistant", content=respuesta)
    return respuesta

@router.post("/chat-web", response_model=ChatResponse)
async def chat_web(request_data: ChatWebRequest, request: Request, db: Session = Depends(get_db)):
    # Detrás del proxy de Railway, request.client es el proxy: la IP real viene en X-Real-IP.
    ip = request.headers.get("x-real-ip") or request.client.host
    # Los rechazos responden 200 porque el widget muestra un error genérico ante cualquier otro código.
    if not limites.permitir(ip):
        return ChatResponse(
            respuesta="Estás enviando demasiados mensajes. Por favor, esperá un rato antes de volver a escribir.",
            estado_actual="ABIERTA"
        )
    if len(request_data.mensaje) > MAX_CARACTERES:
        return ChatResponse(respuesta=MENSAJE_MUY_LARGO, estado_actual="ABIERTA")

    conversation = crud.get_or_create_conversation(db, request_data.session_id, channel="web")

    now = datetime.now(timezone.utc)
    tiempo_limite = now - timedelta(minutes=MINUTOS_VENTANA)
    
    mensajes_recientes = db.query(Message).filter(
        Message.conversation_id == conversation.id,
        Message.role == "user",
        Message.created_at >= tiempo_limite
    ).count()

    if mensajes_recientes >= LIMITE_MENSAJES:
        logger.warning("Spam en la web: conversación %s bloqueada temporalmente.", conversation.id)
        return ChatResponse(
            respuesta="Estás enviando demasiados mensajes. Por favor, esperá unos minutos antes de volver a escribir.",
            estado_actual=conversation.estado
        )

    # El historial se lee antes de guardar: BotLogic agrega el mensaje actual por su cuenta.
    history = crud.get_conversation_history(db, conversation.id)
    crud.add_message(db, conversation.id, role="user", content=request_data.mensaje)

    respuesta_ia = await generar_respuesta(db, conversation, request_data.mensaje, history, channel="web")

    return ChatResponse(
        respuesta=respuesta_ia,
        estado_actual=conversation.estado
    )

def _ultimo_pendiente(db: Session, conversation_id):
    """Último mensaje del usuario sin responder. Los que ya tienen respuesta fija no cuentan."""
    return db.query(Message).filter(
        Message.conversation_id == conversation_id,
        Message.role == "user",
        Message.processed == False
    ).order_by(Message.created_at.desc(), Message.id.desc()).first()

async def procesar_whatsapp_background(numero_cliente: str, mensaje_usuario: str, whatsapp_message_id: str = None, respuesta_fija: str = None):
    """respuesta_fija: se contesta eso sin consultar al modelo (audios, imágenes, textos enormes)."""
    db_gen = get_db()
    db = next(db_gen)
    conversation = None
    try:
        if crud.message_exists_by_whatsapp_id(db, whatsapp_message_id):
            # El wamid no se registra: lleva el teléfono codificado.
            logger.info("Reintento de Meta de un mensaje ya procesado. Se descarta.")
            return

        conversation = crud.get_or_create_conversation(db, session_id=numero_cliente, channel="whatsapp")

        now = datetime.now(timezone.utc)
        tiempo_limite_spam = now - timedelta(minutes=MINUTOS_VENTANA)
        mensajes_recientes = db.query(Message).filter(
            Message.conversation_id == conversation.id,
            Message.role == "user",
            Message.created_at >= tiempo_limite_spam
        ).count()

        if mensajes_recientes >= LIMITE_MENSAJES:
            if mensajes_recientes == LIMITE_MENSAJES:
                await enviar_mensaje_whatsapp(numero_cliente, "Estás enviando demasiados mensajes. Por favor, esperá unos minutos.")
            return

        if len(mensaje_usuario) > MAX_CARACTERES:
            mensaje_usuario, respuesta_fija = mensaje_usuario[:MAX_CARACTERES], MENSAJE_MUY_LARGO

        if respuesta_fija:
            ultima = db.query(Message).filter(
                Message.conversation_id == conversation.id,
                Message.role == "assistant"
            ).order_by(Message.created_at.desc(), Message.id.desc()).first()
            # Varias fotos o audios seguidos reciben un solo aviso.
            repetido = bool(
                ultima and ultima.content == respuesta_fija
                and ultima.created_at.replace(tzinfo=timezone.utc) >= tiempo_limite_spam
            )
            # Se guarda para que cuente en el límite de mensajes y no se reprocese.
            fijo = crud.add_message(db, conversation.id, role="user", content=mensaje_usuario, whatsapp_message_id=whatsapp_message_id)
            crud.mark_messages_processed(db, [fijo.id])
            if not repetido:
                crud.add_message(db, conversation.id, role="assistant", content=respuesta_fija)
                await enviar_mensaje_whatsapp(numero_cliente, respuesta_fija)
            return

        mensaje_db = crud.add_message(db, conversation.id, role="user", content=mensaje_usuario, whatsapp_message_id=whatsapp_message_id)

        mensaje_id = mensaje_db.id
        db.commit()  # no retener una conexión durante la pausa

        await asyncio.sleep(5)

        ultimo_mensaje = _ultimo_pendiente(db, conversation.id)

        if not ultimo_mensaje or mensaje_id != ultimo_mensaje.id:
            print("Fragmento detectado en WhatsApp. Delegando al último mensaje...")
            return

        lock_adquirido = crud.try_acquire_processing_lock(db, conversation.id)

        if not lock_adquirido:
            lock_adquirido = await _esperar_lock_liberado(db, conversation.id)

            if lock_adquirido:
                ultimo_mensaje = _ultimo_pendiente(db, conversation.id)

                if not ultimo_mensaje or mensaje_id != ultimo_mensaje.id:
                    print("Llegó un fragmento más nuevo mientras se esperaba el lock. Delegando...")
                    crud.release_processing_lock(db, conversation.id)
                    return

        if not lock_adquirido:
            logger.warning("No se pudo adquirir el lock de la conversación %s. El próximo mensaje absorberá lo pendiente.", conversation.id)
            return

        try:
            await _responder_pendientes(db, conversation, numero_cliente)
        finally:
            crud.release_processing_lock(db, conversation.id)

    except Exception as e:
        conversation_id = conversation.id if conversation else None
        logger.error(
            f"Error en el procesamiento en segundo plano (conversation_id={conversation_id}): {e}",
            exc_info=True
        )
    finally:
        db.close()

async def _responder_pendientes(db: Session, conversation, numero_cliente: str):
    """Une los mensajes sin responder y contesta. Hay que llamarla con el lock tomado."""
    fragmentos = crud.get_pending_user_messages(db, conversation.id)
    if not fragmentos:
        return

    # Muchos fragmentos seguidos no pueden armar un pedido gigante: quedan los últimos.
    mensaje_unificado = " ".join([msg.content for msg in fragmentos])[-2 * MAX_CARACTERES:]
    ids = [msg.id for msg in fragmentos]
    ultimo_wamid = fragmentos[-1].whatsapp_message_id
    logger.info("Conversación %s: %d mensajes unificados para el LLM.", conversation.id, len(fragmentos))

    history = crud.get_conversation_history(
        db,
        conversation.id,
        exclude_ids=ids,
        max_gap=INACTIVIDAD_NUEVO_TEMA,
        next_message_at=fragmentos[0].created_at,
    )

    if ultimo_wamid:
        await marcar_escribiendo(ultimo_wamid)

    respuesta = await generar_respuesta(
        db, conversation, mensaje_unificado, history,
        channel="whatsapp",
        webhook_phone=crud.normalize_phone_e164(numero_cliente),
    )
    crud.mark_messages_processed(db, ids)
    await enviar_mensaje_whatsapp(numero_cliente, respuesta)

async def recuperar_pendientes(espera: float = 60):
    """Contesta lo que quedó sin responder si el servidor se reinició a mitad de camino.

    Espera antes de empezar para que la instancia anterior termine lo que estaba haciendo.
    """
    await asyncio.sleep(espera)
    db = SessionLocal()
    try:
        limite = datetime.now(timezone.utc) - ANTIGUEDAD_RECUPERABLE
        conversaciones = db.query(Conversation).join(Message).filter(
            Conversation.channel == "whatsapp",
            Message.role == "user",
            Message.processed == False,
            Message.created_at >= limite,
        ).distinct().all()

        for conversation in conversaciones:
            if not crud.try_acquire_processing_lock(db, conversation.id):
                continue
            try:
                await _responder_pendientes(db, conversation, conversation.session_id)
            finally:
                crud.release_processing_lock(db, conversation.id)
    except Exception:
        logger.error("No se pudieron recuperar los mensajes pendientes.", exc_info=True)
    finally:
        db.close()

async def _esperar_lock_liberado(db: Session, conversation_id, max_espera: int = 60, intervalo: int = 2) -> bool:
    transcurrido = 0
    while transcurrido < max_espera:
        await asyncio.sleep(intervalo)
        transcurrido += intervalo
        if crud.try_acquire_processing_lock(db, conversation_id):
            return True
    return False

@router.get("/webhook")
async def verify_webhook(request: Request):
    mode = request.query_params.get("hub.mode")
    token = request.query_params.get("hub.verify_token")
    challenge = request.query_params.get("hub.challenge")

    if mode == "subscribe" and token == settings.WHATSAPP_VERIFY_TOKEN:
        print("✅ Webhook verificado exitosamente por Meta!")
        return int(challenge)
    raise HTTPException(status_code=403, detail="❌ Error de verificación del webhook")

@router.post("/webhook")
async def handle_message(request: Request, background_tasks: BackgroundTasks):
    body = await request.body()
    x_hub_signature_256 = request.headers.get("X-Hub-Signature-256")

    if not verify_webhook_signature(body, x_hub_signature_256):
        raise HTTPException(status_code=401, detail="❌ Firma de webhook inválida.")

    data = await request.json()
    tareas = []

    try:
        for entry in data.get("entry", []):
            for change in entry.get("changes", []):
                value = change.get("value", {})

                for estado in value.get("statuses", []):
                    if estado.get("status") == "failed":
                        logger.error("Meta no pudo entregar un mensaje: %s", [_error_de_meta(err) for err in estado.get("errors", [])])

                for mensaje in value.get("messages", []):
                    tipo = mensaje.get("type")
                    numero, wamid = mensaje.get("from"), mensaje.get("id")
                    if tipo == "text":
                        tareas.append((numero, mensaje.get("text", {}).get("body", ""), wamid, None))
                    elif tipo in TIPOS_SIN_SOPORTE:
                        tareas.append((numero, f"[{tipo}]", wamid, MENSAJE_SOLO_TEXTO))
    except Exception as e:
        print(f"Error parseando el webhook de Meta: {e}")

    if tareas:
        background_tasks.add_task(_procesar_lote, tareas)

    return {"status": "ok"}

async def _procesar_lote(tareas):
    # Juntas y no una detrás de otra: así los fragmentos de un mismo aviso se unifican.
    await asyncio.gather(*(procesar_whatsapp_background(*tarea) for tarea in tareas))

def _error_de_meta(error) -> str:
    """Código y motivo de un error de Meta, sin los números de teléfono que a veces repite."""
    motivo = error.get("message") or error.get("title") or ""
    return f"{error.get('code')} {re.sub(r'[0-9]{6,}', '***', motivo)}"

async def marcar_escribiendo(whatsapp_message_id: str):
    """Marca el mensaje como leído y muestra "escribiendo…". Es cosmético: si falla, se sigue."""
    try:
        async with httpx.AsyncClient() as client:
            await client.post(
                f"https://graph.facebook.com/{GRAPH_API_VERSION}/{settings.PHONE_NUMBER_ID}/messages",
                headers={"Authorization": f"Bearer {settings.WHATSAPP_TOKEN}"},
                json={
                    "messaging_product": "whatsapp",
                    "status": "read",
                    "message_id": whatsapp_message_id,
                    "typing_indicator": {"type": "text"},
                },
            )
    except httpx.HTTPError as e:
        logger.debug("No se pudo mostrar el indicador de escritura: %s", type(e).__name__)

async def enviar_mensaje_whatsapp(numero, texto) -> bool:
    """Envía por la API de Meta. Reintenta una vez los fallos transitorios y registra el resto."""
    url = f"https://graph.facebook.com/{GRAPH_API_VERSION}/{settings.PHONE_NUMBER_ID}/messages"
    headers = {
        "Authorization": f"Bearer {settings.WHATSAPP_TOKEN}",
        "Content-Type": "application/json"
    }
    payload = {
        "messaging_product": "whatsapp",
        "to": numero,
        "type": "text",
        "text": {"body": texto}
    }

    for intento in (1, 2):
        try:
            async with httpx.AsyncClient() as client:
                response = await client.post(url, headers=headers, json=payload)
        except (httpx.ConnectError, httpx.ConnectTimeout) as e:
            error = repr(e)  # no llegó a salir: se puede repetir
        except httpx.HTTPError as e:
            error = repr(e)  # pudo haber llegado: repetir podría duplicar el mensaje
            break
        else:
            if response.is_success:
                return True
            try:
                detalle = _error_de_meta(response.json().get("error", {}))
            except ValueError:
                detalle = "sin detalle"
            error = f"{response.status_code} {detalle}"
            if response.status_code != 429 and response.status_code < 500:
                break
        if intento == 1:
            await asyncio.sleep(1)

    logger.error("No se pudo enviar el mensaje de WhatsApp: %s", error)
    return False
