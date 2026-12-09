"""Proveedor, modelo y parámetros del LLM."""
import asyncio
from types import SimpleNamespace

import pytest

from bot.bot_logic import BotLogic
from bot.core.config import Settings

VARIABLES = ("LLM_BASE_URL", "LLM_MODEL", "LLM_REASONING_EFFORT")


@pytest.fixture
def sin_configurar(monkeypatch):
    for nombre in VARIABLES:
        monkeypatch.delenv(nombre, raising=False)


def test_por_defecto_usa_groq(sin_configurar):
    bot = BotLogic()

    assert str(bot.client.base_url) == "https://api.groq.com/openai/v1/"


def test_por_defecto_pide_gpt_oss_con_razonamiento_bajo(web, llm):
    web("hola")

    pedido = llm.parametros[-1]
    assert pedido["model"] == "openai/gpt-oss-120b"
    assert pedido["reasoning_effort"] == "low"
    assert pedido["max_completion_tokens"] == 800
    assert "max_tokens" not in pedido


def test_proveedor_y_modelo_se_cambian_por_variables(monkeypatch):
    monkeypatch.setenv("LLM_BASE_URL", "https://ejemplo.test/v1")
    monkeypatch.setenv("LLM_MODEL", "otro-modelo")
    monkeypatch.setenv("LLM_REASONING_EFFORT", "")

    bot = BotLogic()
    pedidos = []

    async def create(**kwargs):
        pedidos.append(kwargs)
        return SimpleNamespace(choices=[SimpleNamespace(message=SimpleNamespace(content="ok"))])

    assert str(bot.client.base_url) == "https://ejemplo.test/v1/"
    bot.client = SimpleNamespace(chat=SimpleNamespace(completions=SimpleNamespace(create=create)))
    asyncio.run(bot.procesar("hola", history=[]))

    assert pedidos[0]["model"] == "otro-modelo"
    assert "reasoning_effort" not in pedidos[0]  # no todos los modelos lo aceptan


@pytest.mark.parametrize("contenido", ["", None])
def test_una_respuesta_vacia_se_informa_como_error(contenido):
    bot = BotLogic()

    async def create(**kwargs):
        return SimpleNamespace(choices=[SimpleNamespace(message=SimpleNamespace(content=contenido))])

    bot.client = SimpleNamespace(chat=SimpleNamespace(completions=SimpleNamespace(create=create)))

    salida = asyncio.run(bot.procesar("hola", history=[]))

    assert salida["respuesta"] == "Hubo un error al procesar tu consulta."


def test_la_configuracion_ignora_variables_de_otros_servicios_en_el_env(tmp_path):
    env = tmp_path / ".env"
    env.write_text("SECRET_KEY=del-panel-admin\nLLM_API_KEY=x\n", encoding="utf-8")

    Settings(_env_file=env)


def test_se_pide_respuesta_con_formato_fijo(web, llm):
    web("hola")

    formato = llm.parametros[-1]["response_format"]["json_schema"]
    assert formato["strict"] is True
    assert set(formato["schema"]["required"]) == {"idioma", "respuesta", "name", "email", "phone", "extraction_confidence"}


def test_si_el_proveedor_rechaza_el_formato_se_reintenta_sin_el():
    bot = BotLogic()
    pedidos = []

    async def create(**kwargs):
        pedidos.append(kwargs)
        if "response_format" in kwargs:
            error = RuntimeError("formato no soportado")
            error.status_code = 400
            raise error
        return SimpleNamespace(choices=[SimpleNamespace(message=SimpleNamespace(content="Hola"))])

    bot.client = SimpleNamespace(chat=SimpleNamespace(completions=SimpleNamespace(create=create)))

    salida = asyncio.run(bot.procesar("hola", history=[]))

    assert salida["respuesta"] == "Hola"
    assert len(pedidos) == 2
