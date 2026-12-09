"""Límites contra abuso: el cupo del LLM es compartido, nadie debe poder agotarlo solo."""
import uuid

from fastapi.testclient import TestClient

from bot.api import routes
from bot.core import limites
from bot.main import app


def _web(mensaje, ip="203.0.113.1"):
    return TestClient(app).post(
        "/api/chat-web",
        json={"session_id": str(uuid.uuid4()), "mensaje": mensaje},
        headers={"X-Real-IP": ip},
    )


def test_mensaje_web_demasiado_largo_no_llega_al_llm(llm):
    r = _web("a" * (routes.MAX_CARACTERES + 1))

    assert r.status_code == 200
    assert "largo" in r.json()["respuesta"]
    assert llm == []


def test_mensaje_web_en_el_limite_se_responde(llm):
    r = _web("a" * routes.MAX_CARACTERES)

    assert r.json()["respuesta"] == "respuesta 1"


def test_una_ip_no_puede_saltarse_el_limite_cambiando_de_sesion(llm):
    for _ in range(limites.MAX_POR_MINUTO):
        _web("hola")

    r = _web("hola")

    assert r.status_code == 200
    assert "demasiados mensajes" in r.json()["respuesta"]
    assert len(llm) == limites.MAX_POR_MINUTO


def test_el_limite_de_una_ip_no_afecta_a_otra(llm):
    for _ in range(limites.MAX_POR_MINUTO + 1):
        _web("hola")

    r = _web("hola", ip="203.0.113.2")

    assert r.json()["respuesta"] == f"respuesta {limites.MAX_POR_MINUTO + 1}"


def test_limite_por_ventana_se_libera_y_hay_tope_diario(monkeypatch):
    reloj = [1000.0]
    monkeypatch.setattr(limites.time, "monotonic", lambda: reloj[0])

    aceptados = 0
    for _ in range(limites.MAX_POR_DIA + 5):
        aceptados += limites.permitir("ip")
        reloj[0] += 61

    assert aceptados == limites.MAX_POR_DIA
    reloj[0] += 24 * 3600
    assert limites.permitir("ip")


def test_mensaje_whatsapp_demasiado_largo_no_llega_al_llm(llm, whatsapp):
    whatsapp("hola")
    whatsapp("a" * (routes.MAX_CARACTERES + 1))

    assert len(llm) == 1  # solo el "hola"


def test_muchos_mensajes_largos_no_inflan_el_pedido_al_llm(llm, web):
    for _ in range(6):
        web("a" * routes.MAX_CARACTERES)

    assert sum(len(texto) for _, texto in llm[-1]) <= 6000 + routes.MAX_CARACTERES
