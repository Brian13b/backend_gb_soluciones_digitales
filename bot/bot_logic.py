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
        
    def _parse_extraction_json(self, text: str) -> dict:
        pattern = r'\[CONTACT_EXTRACTION\](.*?)\[\/CONTACT_EXTRACTION\]'
        match = re.search(pattern, text, re.DOTALL | re.IGNORECASE)
        
        if match:
            json_str = match.group(1).strip()
            try:
                datos = json.loads(json_str)
                return datos if isinstance(datos, dict) else {}
            except json.JSONDecodeError as e:
                print(f"⚠️ Error parseando el JSON de extracción: {e}")
                return {}
        return {}
    
    def _strip_extraction_markers(self, text: str) -> str:
        pattern = r'\[CONTACT_EXTRACTION\].*?\[\/CONTACT_EXTRACTION\]'
        texto = re.sub(pattern, '', text, flags=re.DOTALL | re.IGNORECASE)

        # Si la respuesta se cortó, el bloque queda abierto: se descarta hasta el final.
        marcador = "[CONTACT_EXTRACTION]"
        inicio = texto.upper().find(marcador)
        if inicio == -1:
            # El corte también puede caer a mitad del marcador de apertura.
            cola = texto.rfind("[")
            if cola != -1 and marcador.startswith(texto[cola:].rstrip().upper()):
                inicio = cola
        if inicio != -1:
            texto = texto[:inicio]
        return texto.strip()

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
            response = await self.client.chat.completions.create(**parametros)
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
            
            extracted_data = self._parse_extraction_json(raw_response)
            
            respuesta_visible = self._strip_extraction_markers(raw_response)
            if not respuesta_visible:
                if not extracted_data:
                    raise ValueError("el modelo devolvió solo un bloque interno incompleto")
                respuesta_visible = "¡Listo, gracias! Ya tomé tus datos."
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