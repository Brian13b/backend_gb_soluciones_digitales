"""El prompt del sistema: tamaño y lo que el código necesita de él."""
import re

from bot.bot_logic import BotLogic


from shared.models import Message


def prompt_final():
    bot = BotLogic()
    return bot._cargar_system_prompt().replace("{catalogo}", bot.manager.obtener_catalogo_completo())


def test_entra_varias_veces_en_el_cupo_por_minuto_de_groq():
    # Unos 4 caracteres por token en español: 6.000 caracteres son cerca de 1.500 tokens.
    assert len(prompt_final()) <= 6000


def test_incluye_cada_servicio_una_sola_vez():
    texto = prompt_final()

    for servicio in BotLogic().manager.data.values():
        assert texto.count(servicio["nombre"]) == 1


def test_el_bloque_de_extraccion_de_ejemplo_lo_entiende_el_codigo():
    bot = BotLogic()
    bloques = re.findall(r"\[CONTACT_EXTRACTION\]\s*\{.*?\}\s*\[/CONTACT_EXTRACTION\]", prompt_final(), re.DOTALL)

    assert bloques
    datos = bot._parse_extraction_json(bloques[0])
    assert {"name", "email", "phone", "extraction_confidence"} <= datos.keys()


def test_solo_el_primer_mensaje_de_whatsapp_lleva_la_presentacion(whatsapp, llm, db):
    whatsapp("Hola")
    whatsapp("Quiero una web")

    respuestas = [m.content for m in db.query(Message).filter(Message.role == "assistant").order_by(Message.created_at)]
    assert respuestas[0].startswith("¡Hola! Soy GiBi")
    assert respuestas[0].endswith("respuesta 1")
    assert respuestas[1] == "respuesta 2"
