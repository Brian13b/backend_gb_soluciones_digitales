"""Sesiones web y llamada al LLM."""
import asyncio
from types import SimpleNamespace

import httpx

from bot.api import routes
from bot.main import app
from conftest import SESION_WEB

NUMERO = "5493430000099"


def test_web_rechaza_un_telefono_como_session_id(web, llm):
    respuesta = web("hola", sesion=NUMERO)

    assert respuesta.status_code == 422
    assert llm == []


def test_la_web_no_puede_dejar_sin_respuesta_a_un_numero_de_whatsapp(web, whatsapp, llm):
    web("hola", sesion=NUMERO)

    whatsapp("Hola", numero=NUMERO)
    whatsapp("Quiero una web", numero=NUMERO)

    assert llm[-1][-1] == ("user", "Quiero una web")


def test_el_servidor_atiende_otros_pedidos_mientras_espera_al_llm(monkeypatch):
    async def escenario():
        llm_respondio = asyncio.Event()

        async def create(**kwargs):
            # El LLM solo responde después de que /health haya contestado.
            await asyncio.wait_for(llm_respondio.wait(), timeout=2)
            respuesta = SimpleNamespace(content="ok")
            return SimpleNamespace(choices=[SimpleNamespace(message=respuesta)])

        cliente = SimpleNamespace(chat=SimpleNamespace(completions=SimpleNamespace(create=create)))
        monkeypatch.setattr(routes.bot, "client", cliente)

        transporte = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(transport=transporte, base_url="http://test") as http:
            chat = asyncio.create_task(
                http.post("/api/chat-web", json={"session_id": SESION_WEB, "mensaje": "hola"})
            )
            await asyncio.sleep(0.2)
            salud = await http.get("/health")
            llm_respondio.set()
            return salud, await chat

    salud, chat = asyncio.run(escenario())

    assert salud.status_code == 200
    assert chat.json()["respuesta"] == "ok"


def test_web_no_retiene_una_conexion_mientras_espera_al_llm(web, llm):
    web("hola")

    assert llm.conexiones_en_uso == [0]


def test_whatsapp_no_retiene_una_conexion_mientras_espera_al_llm(whatsapp, llm):
    whatsapp("Hola")
    whatsapp("Quiero una web")

    assert llm.conexiones_en_uso == [0, 0]
