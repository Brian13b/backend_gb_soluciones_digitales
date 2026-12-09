"""Contacto en ambos canales, indicador de escritura, métricas y mensajes pendientes."""
import asyncio
import json
import logging
from datetime import timedelta
from types import SimpleNamespace

import httpx
import pytest

from bot import crud
from bot.api import routes
from bot.bot_logic import PRESENTACION
from shared.models import Contact, Conversation

NUMERO = "5493430000001"
_marcar_real = getattr(routes, "marcar_escribiendo", None)

CON_CONTACTO = (
    'Gracias, Ana.\n[CONTACT_EXTRACTION]{"name": "Ana", "email": "ana@example.com", '
    '"extraction_confidence": 0.9}[/CONTACT_EXTRACTION]'
)


def _llm(monkeypatch, contenido, uso=None):
    async def create(**kwargs):
        mensaje = SimpleNamespace(content=contenido)
        return SimpleNamespace(choices=[SimpleNamespace(message=mensaje)], usage=uso)

    cliente = SimpleNamespace(chat=SimpleNamespace(completions=SimpleNamespace(create=create)))
    monkeypatch.setattr(routes.bot, "client", cliente)


@pytest.mark.parametrize("canal", ["web", "whatsapp"])
def test_en_ambos_canales_se_guarda_el_contacto_y_se_avisa_una_vez(canal, web, whatsapp, db, monkeypatch):
    avisos = []
    monkeypatch.setattr(routes, "notify_new_lead", lambda *args: avisos.append(1))
    _llm(monkeypatch, CON_CONTACTO)
    enviar = web if canal == "web" else whatsapp

    enviar("soy Ana, ana@example.com")
    enviar("gracias")

    assert db.query(Contact).one().email == "ana@example.com"
    assert db.query(Conversation).one().estado == "CONTACTADA"
    assert avisos == [1]


def test_cada_llamada_al_llm_registra_tokens_y_demora(web, monkeypatch, caplog):
    _llm(monkeypatch, "ok", uso=SimpleNamespace(prompt_tokens=1078, completion_tokens=78))

    with caplog.at_level(logging.INFO):
        web("hola")

    assert "1078" in caplog.text and "78" in caplog.text and "segundos" in caplog.text


def test_whatsapp_muestra_escribiendo_antes_de_consultar_al_modelo(llm, whatsapp, monkeypatch):
    marcados = []

    async def marcar(wamid):
        marcados.append((wamid, len(llm)))

    monkeypatch.setattr(routes, "marcar_escribiendo", marcar)

    whatsapp("quiero", "una web")

    assert marcados == [("wamid.2", 0)]


@pytest.mark.parametrize("resultado", [200, 400, httpx.ConnectError("sin red")])
def test_marcar_escribiendo_manda_el_pedido_correcto_y_no_falla(monkeypatch, resultado):
    pedidos = []
    cliente_real = httpx.AsyncClient

    def atender(pedido):
        pedidos.append(json.loads(pedido.content))
        if isinstance(resultado, Exception):
            raise resultado
        return httpx.Response(resultado, json={})

    monkeypatch.setattr(routes.httpx, "AsyncClient", lambda: cliente_real(transport=httpx.MockTransport(atender)))

    asyncio.run(_marcar_real("wamid.7"))

    assert pedidos == [{
        "messaging_product": "whatsapp", "status": "read", "message_id": "wamid.7",
        "typing_indicator": {"type": "text"},
    }]


def _pendiente(db, hace):
    conversacion = crud.get_or_create_conversation(db, NUMERO, channel="whatsapp")
    mensaje = crud.add_message(db, conversacion.id, role="user", content="quiero una web")
    mensaje.created_at -= hace
    db.commit()


def test_al_arrancar_se_contestan_los_mensajes_que_quedaron_sin_respuesta(llm, whatsapp, db, monkeypatch):
    enviados = []

    async def enviar(numero, texto):
        enviados.append((numero, texto))

    monkeypatch.setattr(routes, "enviar_mensaje_whatsapp", enviar)
    _pendiente(db, timedelta(minutes=2))

    asyncio.run(routes.recuperar_pendientes(espera=0))
    asyncio.run(routes.recuperar_pendientes(espera=0))

    assert enviados == [(NUMERO, f"{PRESENTACION} respuesta 1")]


def test_al_arrancar_no_se_contestan_mensajes_viejos(llm, whatsapp, db):
    _pendiente(db, timedelta(hours=2))

    asyncio.run(routes.recuperar_pendientes(espera=0))

    assert llm == []


def test_los_mensajes_de_una_conversacion_salen_en_orden_cronologico(db):
    conversacion = crud.get_or_create_conversation(db, NUMERO, channel="whatsapp")
    primero = crud.add_message(db, conversacion.id, role="user", content="segundo")
    segundo = crud.add_message(db, conversacion.id, role="assistant", content="primero")
    segundo.created_at = primero.created_at - timedelta(minutes=1)
    db.commit()
    db.expire_all()

    assert [m.content for m in db.get(Conversation, conversacion.id).messages] == ["primero", "segundo"]
