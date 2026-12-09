"""Webhook de Meta y envío de respuestas por WhatsApp."""
import asyncio
import hashlib
import hmac
import json
import logging
from types import SimpleNamespace

import httpx
import pytest
from fastapi.testclient import TestClient

from bot.api import routes
from bot.bot_logic import PRESENTACION
from bot.core.config import settings
from bot.main import app

NUMERO = "5493430000001"
_envio_real = routes.enviar_mensaje_whatsapp


@pytest.fixture
def enviados(whatsapp, monkeypatch):
    lista = []

    async def enviar(numero, texto):
        lista.append((numero, texto))

    monkeypatch.setattr(routes, "enviar_mensaje_whatsapp", enviar)
    return lista


def texto(contenido, wamid, numero=NUMERO):
    return {"from": numero, "id": wamid, "type": "text", "text": {"body": contenido}}


def otro(tipo, wamid, numero=NUMERO):
    return {"from": numero, "id": wamid, "type": tipo, tipo: {}}


def avisar(*mensajes, secreto="test", **extra):
    """Llama al webhook como lo haría Meta."""
    cuerpo = json.dumps({"entry": [{"changes": [{"value": {"messages": list(mensajes), **extra}}]}]}).encode()
    firma = hmac.new(secreto.encode(), cuerpo, hashlib.sha256).hexdigest()
    return TestClient(app).post(
        "/api/webhook", content=cuerpo, headers={"X-Hub-Signature-256": f"sha256={firma}"}
    )


def test_sin_secreto_configurado_se_rechaza_el_webhook(llm, enviados, monkeypatch):
    monkeypatch.setattr(settings, "WHATSAPP_APP_SECRET", "")

    r = avisar(texto("hola", "w1"), secreto="")

    assert r.status_code == 401
    assert llm == []


def test_se_procesan_todos_los_mensajes_de_un_aviso(llm, enviados):
    avisar(texto("quiero", "w1"), texto("una app", "w2"))

    assert llm[-1] == [("user", "quiero una app")]


def test_se_responde_a_cada_numero_del_aviso(llm, enviados):
    avisar(texto("hola", "w1"), texto("buenas", "w2", numero="5493430000002"))

    assert sorted(numero for numero, _ in enviados) == [NUMERO, "5493430000002"]


def test_el_primer_mensaje_lo_contesta_el_modelo(llm, enviados):
    avisar(texto("Cuánto sale una web?", "w1"))

    assert llm == [[("user", "Cuánto sale una web?")]]
    assert enviados == [(NUMERO, f"{PRESENTACION} respuesta 1")]


@pytest.mark.parametrize("tipo", ["audio", "image", "document"])
def test_a_lo_que_no_es_texto_se_avisa_una_sola_vez(llm, enviados, tipo):
    avisar(otro(tipo, "w1"))
    avisar(otro(tipo, "w1"))  # reintento de Meta
    avisar(otro(tipo, "w2"))  # segunda foto o audio seguido

    assert enviados == [(NUMERO, routes.MENSAJE_SOLO_TEXTO)]
    assert llm == []


def test_una_reaccion_no_genera_respuesta(llm, enviados):
    avisar(otro("reaction", "w1"))

    assert enviados == []
    assert llm == []


@pytest.mark.parametrize("segundo", [otro("image", "w2"), texto("a" * 2000, "w2")])
def test_un_texto_seguido_de_algo_que_no_se_procesa_igual_se_contesta(llm, enviados, segundo):
    avisar(texto("quiero una web", "w1"), segundo)

    # El turno actual es el texto pendiente; lo otro, ya contestado, queda en el historial.
    assert len(llm) == 1
    assert llm[0][-1] == ("user", "quiero una web")
    assert (NUMERO, "respuesta 1") in enviados


def test_un_envio_rechazado_por_meta_queda_registrado(llm, enviados, caplog):
    estado = {"status": "failed", "errors": [{"code": 131047, "title": "Re-engagement message"}]}

    with caplog.at_level(logging.ERROR):
        avisar(statuses=[estado])

    assert "131047" in caplog.text


def _meta(monkeypatch, *resultados):
    """Reemplaza la API de Meta: cada intento consume un status code o una excepción."""
    pedidos = []
    pendientes = list(resultados)

    def atender(pedido):
        pedidos.append(pedido)
        resultado = pendientes.pop(0)
        if isinstance(resultado, Exception):
            raise resultado
        return httpx.Response(resultado, json={})

    cliente_real = httpx.AsyncClient
    falso = SimpleNamespace(
        AsyncClient=lambda: cliente_real(transport=httpx.MockTransport(atender)),
        HTTPError=httpx.HTTPError,
        ConnectError=httpx.ConnectError,
        ConnectTimeout=httpx.ConnectTimeout,
    )

    async def sin_esperar(segundos):
        pass

    monkeypatch.setattr(routes, "httpx", falso)
    monkeypatch.setattr(routes, "asyncio", SimpleNamespace(sleep=sin_esperar))
    return pedidos


@pytest.mark.parametrize("falla", [500, 429, httpx.ConnectError("sin red")])
def test_un_fallo_transitorio_de_envio_se_reintenta(monkeypatch, falla):
    pedidos = _meta(monkeypatch, falla, 200)

    assert asyncio.run(_envio_real(NUMERO, "hola")) is True
    assert len(pedidos) == 2


@pytest.mark.parametrize("fallas", [(400,), (500, 500), (httpx.ReadTimeout("lento"),)])
def test_un_envio_que_no_sale_se_registra_como_error(monkeypatch, caplog, fallas):
    pedidos = _meta(monkeypatch, *fallas)

    with caplog.at_level(logging.ERROR):
        assert asyncio.run(_envio_real(NUMERO, "hola")) is False

    assert len(pedidos) == len(fallas)
    assert "No se pudo enviar" in caplog.text


def test_se_usa_una_version_vigente_de_la_api_de_meta(monkeypatch):
    pedidos = _meta(monkeypatch, 200)

    asyncio.run(_envio_real(NUMERO, "hola"))

    assert pedidos[0].url.path.startswith("/v26.0/")


def test_un_sticker_no_genera_respuesta(llm, enviados):
    avisar(otro("sticker", "w1"))

    assert enviados == []
