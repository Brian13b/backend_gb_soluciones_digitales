"""Los logs sirven para depurar sin guardar teléfonos ni lo que escriben los clientes."""
import asyncio
import logging
from types import SimpleNamespace

import httpx
import pytest

from bot.api import routes
from bot.database import engine

NUMERO = "5493430000001"
SECRETO = "mi clave es girasol"
_envio_real = routes.enviar_mensaje_whatsapp


@pytest.fixture
def salida(capsys, caplog):
    """Todo lo que se imprimió o registró."""
    caplog.set_level(logging.DEBUG)

    def leer():
        capturado = capsys.readouterr()
        return capturado.out + capturado.err + caplog.text

    return leer


def _llm_que_falla(monkeypatch, error):
    async def create(**kwargs):
        raise error

    cliente = SimpleNamespace(chat=SimpleNamespace(completions=SimpleNamespace(create=create)))
    monkeypatch.setattr(routes.bot, "client", cliente)


def test_un_mensaje_normal_y_su_reintento_no_dejan_datos(llm, whatsapp, salida):
    whatsapp(SECRETO)
    asyncio.run(routes.procesar_whatsapp_background(NUMERO, SECRETO, "wamid.1"))

    texto = salida()
    assert SECRETO not in texto and NUMERO not in texto and "wamid." not in texto


def test_un_lock_ocupado_no_registra_el_numero(llm, whatsapp, salida, monkeypatch):
    async def ocupado(db, conversation_id):
        return False

    monkeypatch.setattr(routes.crud, "try_acquire_processing_lock", lambda db, conversation_id: False)
    monkeypatch.setattr(routes, "_esperar_lock_liberado", ocupado)

    whatsapp(SECRETO)

    texto = salida()
    assert "lock" in texto
    assert NUMERO not in texto


def test_un_error_inesperado_no_registra_el_numero(llm, whatsapp, salida, monkeypatch):
    def romper(*args, **kwargs):
        raise RuntimeError("base caída")

    monkeypatch.setattr(routes.crud, "get_pending_user_messages", romper)

    whatsapp(SECRETO)

    texto = salida()
    assert "base caída" in texto
    assert NUMERO not in texto


def test_un_error_del_llm_no_registra_lo_que_devolvio_el_proveedor(web, salida, monkeypatch):
    error = RuntimeError(f"failed_generation: {SECRETO}")
    error.status_code = 400
    _llm_que_falla(monkeypatch, error)

    web("hola")

    texto = salida()
    assert "RuntimeError" in texto and "400" in texto
    assert SECRETO not in texto


def test_un_rechazo_de_meta_no_registra_el_numero(salida, monkeypatch):
    cliente_real = httpx.AsyncClient

    def atender(pedido):
        return httpx.Response(400, json={"error": {"code": 131030, "message": f"{NUMERO} not in allowed list"}})

    monkeypatch.setattr(routes.httpx, "AsyncClient", lambda: cliente_real(transport=httpx.MockTransport(atender)))

    asyncio.run(_envio_real(NUMERO, SECRETO))

    texto = salida()
    assert "131030" in texto
    assert NUMERO not in texto


def test_los_errores_de_base_no_incluyen_los_valores_guardados():
    assert engine.hide_parameters
