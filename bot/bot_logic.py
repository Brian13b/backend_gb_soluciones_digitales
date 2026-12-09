import os
import json
import logging
import time
import re
from dotenv import load_dotenv
from openai import AsyncOpenAI
from bot.services.servicio_manager import ServicioManager

load_dotenv()

# Cualquier proveedor compatible con la API de OpenAI. Por defecto, Groq.
BASE_URL = "https://api.groq.com/openai/v1"
MODELO = "openai/gpt-oss-120b"
PRESENTACION = "¡Hola! Soy GiBi, el asistente virtual de GB Soluciones Digitales."
# El proveedor limita por tokens por minuto: el historial largo se recorta desde lo más viejo.
MAX_CARACTERES_HISTORIAL = 6000


def _recortar_historial(history):
    total, desde = 0, len(history)
    while desde and total + len(history[desde - 1]["content"]) <= MAX_CARACTERES_HISTORIAL:
        desde -= 1
        total += len(history[desde]["content"])
    return history[desde:]

CAMPOS_CONTACTO = ("name", "email", "phone", "extraction_confidence")

# Con formato fijo el modelo no puede mezclar el mensaje con los datos de contacto.
FORMATO_RESPUESTA = {
    "type": "json_schema",
    "json_schema": {
        "name": "respuesta_gibi",
        "strict": True,
        "schema": {
            "type": "object",
            "properties": {
                # Va primero: nombrar el idioma antes de escribir hace que lo respete.
                "idioma": {"type": "string", "description": "Idioma del último mensaje de la persona."},
                "respuesta": {
                    "type": "string",
                    "description": "Mensaje para la persona, escrito en el idioma indicado arriba.",
                },
                "name": {"type": ["string", "null"]},
                "email": {"type": ["string", "null"]},
                "phone": {"type": ["string", "null"]},
                "extraction_confidence": {"type": "number"},
            },
            "required": ["idioma", "respuesta", *CAMPOS_CONTACTO],
            "additionalProperties": False,
        },
    },
}

# Restos del formato anterior o de un proveedor sin formato fijo. El modelo a veces
# escribe mal los marcadores o los omite, así que se reconocen todas las variantes.
_MARCADOR = r"\[\s*/?\s*CONTACT_EXTRACTION\s*\]"
_DATOS_SUELTOS = r'\{\s*"(?:name|email|phone|extraction_confidence)"\s*:[^{}]*\}'
_BLOQUE = rf"{_MARCADOR}(?:\s*\{{[^{{}}]*\}})?(?:\s*{_MARCADOR})?|{_DATOS_SUELTOS}"


def _solo_texto(texto: str) -> str:
    """Primer tramo de texto para la persona. Lo que sigue a un bloque son turnos inventados."""
    for indice, tramo in enumerate(re.split(_BLOQUE, texto, flags=re.IGNORECASE)):
        # Datos cortados a la mitad.
        tramo = re.split(r'\{\s*"(?:name|email|phone|extraction_confidence)"', tramo)[0]
        cola = tramo.rfind("[")
        if cola != -1:
            resto = tramo[cola:].rstrip().upper()
            if any(m.startswith(resto) for m in ("[CONTACT_EXTRACTION]", "[/CONTACT_EXTRACTION]")):
                tramo = tramo[:cola]
        tramo = tramo.strip()
        if indice and tramo.startswith(("{", "[", '"')):
            continue
        if tramo:
            return tramo
    return ""


def _interpretar(cruda: str):
    """Devuelve el texto visible y los datos de contacto de lo que contestó el modelo."""
    try:
        datos = json.loads(cruda)
    except json.JSONDecodeError:
        if re.match(r'\s*\{\s*"(?:idioma|respuesta)"', cruda):
            raise ValueError("el modelo devolvió una respuesta cortada")
        datos = None

    if isinstance(datos, dict) and "respuesta" in datos:
        texto = _solo_texto(str(datos["respuesta"] or ""))
        if not texto:
            raise ValueError("el modelo devolvió una respuesta sin texto")
        return texto, {campo: datos.get(campo) for campo in CAMPOS_CONTACTO}

    extraido = {}
    for bloque in re.findall(_DATOS_SUELTOS, cruda):
        try:
            extraido = json.loads(bloque)
            break
        except json.JSONDecodeError:
            logger.warning("El modelo devolvió datos de contacto mal formados.")
    texto = _solo_texto(cruda)
    if not texto:
        if not extraido:
            raise ValueError("el modelo devolvió solo un bloque interno incompleto")
        texto = "¡Listo, gracias! Ya tomé tus datos."
    return texto, extraido


logger = logging.getLogger(__name__)


class BotLogic:
    def __init__(self):
        self.manager = ServicioManager()
        self.modelo = os.getenv("LLM_MODEL") or MODELO
        # Vacío = no enviarlo: no todos los modelos aceptan este parámetro.
        self.razonamiento = os.getenv("LLM_REASONING_EFFORT", "low")
        api_key = os.getenv("LLM_API_KEY")
        if api_key:
            base_url = os.getenv("LLM_BASE_URL") or BASE_URL
            self.client = AsyncOpenAI(api_key=api_key, base_url=base_url, timeout=20.0, max_retries=1)
            print(f"✅ LLM configurado: {self.modelo} en {base_url}")
        else:
            self.client = None
            print("❌ Falta LLM_API_KEY: el bot no va a responder consultas.")

    def _cargar_system_prompt(self):
        ruta_actual = os.path.dirname(os.path.abspath(__file__))
        ruta_prompt = os.path.join(ruta_actual, "SYSTEM_PROMPT.md")
        try:
            with open(ruta_prompt, "r", encoding="utf-8") as archivo:
                return archivo.read()
        except Exception as e:
            print(f"❌ Error cargando System Prompt: {e}")
            return "Eres el asistente de GB Soluciones Digitales."
        
    async def _consultar(self, parametros):
        try:
            return await self.client.chat.completions.create(response_format=FORMATO_RESPUESTA, **parametros)
        except Exception as e:
            # El proveedor puede rechazar el formato fijo o no lograr cumplirlo: se pide sin él.
            if getattr(e, "status_code", None) != 400:
                raise
            logger.warning("El proveedor rechazó el formato fijo. Se reintenta sin él.")
            return await self.client.chat.completions.create(**parametros)

    async def procesar(self, mensaje, history=[], channel="web", datos_confirmados=None, webhook_phone=None):
        if not self.client:
            return {
                "respuesta": "Modo offline activado.",
                "extracted_contact": {}
            }

        catalogo = self.manager.obtener_catalogo_completo()
        system_prompt_base = self._cargar_system_prompt()

        system_prompt = system_prompt_base.replace("{catalogo}", catalogo)
        system_prompt += f"\n\nCONTEXTO DE CANAL: El usuario se comunica a través de {channel}."
        # En la web el widget ya saluda. En WhatsApp se antepone acá: el modelo no siempre lo hacía.
        presentarse = channel == "whatsapp" and not history
        if presentarse:
            system_prompt += "\nEl sistema ya antepone tu presentación a esta respuesta: no saludes ni te presentes."

        if webhook_phone:
            system_prompt += f"\nEl número de teléfono de origen del usuario es: {webhook_phone} (ya en formato E.164, con '+'). Si el usuario indica 'este mismo', 'el mío' o similar al pedirle su número, DEBES extraer exactamente este número, en este mismo formato, en el JSON."

        if datos_confirmados:
            system_prompt += f"\n\nREGLA ESTRICTA - DATOS YA CONFIRMADOS DEL USUARIO:\n"
            for campo, valor in datos_confirmados.items():
                if valor:
                    system_prompt += f"- {campo.capitalize()}: {valor} (NO vuelvas a pedir esta información bajo ninguna circunstancia)\n"
                    
        if datos_confirmados and (datos_confirmados.get("email") or datos_confirmados.get("teléfono")):
            system_prompt += "Ya tenés cómo contactarla: no pidas teléfono ni email. Si hace falta, decile que el desarrollador le escribe por ese medio."

        mensajes_api = [{"role": "system", "content": system_prompt}]
        mensajes_api.extend(_recortar_historial(history))
        mensajes_api.append({"role": "user", "content": mensaje})

        parametros = {
            "model": self.modelo,
            "messages": mensajes_api,
            "temperature": 0.3,
            "max_completion_tokens": 800,  # incluye margen para el razonamiento
        }
        if self.razonamiento:
            parametros["reasoning_effort"] = self.razonamiento

        try:
            inicio = time.monotonic()
            response = await self._consultar(parametros)
            uso = getattr(response, "usage", None)
            logger.info(
                "LLM: %.1f segundos, %s tokens de entrada y %s de salida.",
                time.monotonic() - inicio,
                getattr(uso, "prompt_tokens", "?"),
                getattr(uso, "completion_tokens", "?"),
            )
            raw_response = response.choices[0].message.content
            if not raw_response:
                raise ValueError("el modelo devolvió una respuesta vacía")
            
            respuesta_visible, extracted_data = _interpretar(raw_response)
            if presentarse:
                respuesta_visible = f"{PRESENTACION} {respuesta_visible}"

            return {
                "respuesta": respuesta_visible,
                "extracted_contact": extracted_data
            }
            
        except Exception as e:
            # El texto del error del proveedor puede incluir parte de la conversación.
            detalle = f"{type(e).__name__} {getattr(e, 'status_code', '')} {getattr(e, 'code', '') or ''}"
            if isinstance(e, ValueError):
                detalle += f" {e}"  # mensajes propios, como la respuesta vacía
            print(f"Error de conexión con el LLM: {detalle}")
            return {
                "respuesta": "Hubo un error al procesar tu consulta.",
                "extracted_contact": {}
            }