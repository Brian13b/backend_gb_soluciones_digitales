"""Qué historial recibe el LLM en cada canal."""
from datetime import timedelta

from shared.models import Conversation


def envejecer(db, delta):
    """Corre hacia atrás las fechas de todo lo guardado."""
    for conversacion in db.query(Conversation).all():
        conversacion.updated_at -= delta
        for mensaje in conversacion.messages:
            mensaje.created_at -= delta
    db.commit()


def del_usuario(llamada):
    return [contenido for rol, contenido in llamada if rol == "user"]


def test_web_envia_el_mensaje_actual_una_sola_vez(web, llm):
    web("Hola, necesito una tienda online")

    assert llm[-1] == [("user", "Hola, necesito una tienda online")]


def test_web_conserva_los_turnos_anteriores_en_orden(web, llm):
    web("Vendo ropa")
    web("Me llamo Ana")

    assert llm[-1] == [("user", "Vendo ropa"), ("assistant", "respuesta 1"), ("user", "Me llamo Ana")]


def test_whatsapp_conserva_lo_que_dijo_el_usuario(whatsapp, llm):
    whatsapp("Hola")
    whatsapp("Vendo ropa")
    whatsapp("Me llamo Ana")

    assert del_usuario(llm[-1]) == ["Hola", "Vendo ropa", "Me llamo Ana"]


def test_whatsapp_no_repite_los_fragmentos_que_unifica(whatsapp, llm):
    whatsapp("Hola")
    whatsapp("quiero", "una app", "para mi gimnasio")

    assert len(llm) == 2  # el "Hola" y los tres fragmentos juntos
    assert del_usuario(llm[-1]) == ["Hola", "quiero una app para mi gimnasio"]


def test_whatsapp_descarta_el_tema_viejo_aunque_lleguen_dos_mensajes_seguidos(whatsapp, llm, db):
    whatsapp("Hola")
    whatsapp("tema viejo")
    envejecer(db, timedelta(days=3))

    whatsapp("Hola de nuevo", "tengo otro proyecto")

    assert llm[-1] == [("user", "Hola de nuevo tengo otro proyecto")]


def test_whatsapp_no_recupera_el_tema_viejo_en_el_turno_siguiente(whatsapp, llm, db):
    whatsapp("Hola")
    whatsapp("tema viejo")
    envejecer(db, timedelta(days=3))
    whatsapp("tengo otro proyecto")

    whatsapp("es para un gimnasio")

    assert del_usuario(llm[-1]) == ["tengo otro proyecto", "es para un gimnasio"]
