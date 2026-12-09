"""Entorno de pruebas: SQLite temporal, OpenAI y Meta simulados. No usa red ni claves reales."""
import asyncio
import os
import sys
import tempfile
from types import SimpleNamespace

import pytest

# Todo esto va antes de importar el bot. Se trabaja desde una carpeta temporal para que
# la configuración no lea el .env del proyecto; load_dotenv no pisa variables ya definidas.
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
_TMP = tempfile.mkdtemp()
os.chdir(_TMP)
_DB = os.path.join(_TMP, "test.db").replace("\\", "/")
os.environ.update(
    DATABASE_URL=f"sqlite:///{_DB}",
    LLM_API_KEY="clave-de-prueba",
    LLM_BASE_URL="",
    LLM_MODEL="",
    LLM_REASONING_EFFORT="low",
    WHATSAPP_APP_SECRET="test",
    WHATSAPP_TOKEN="test",
    WHATSAPP_VERIFY_TOKEN="test",
    PHONE_NUMBER_ID="1",
    VAPID_PRIVATE_KEY="",
    VAPID_PUBLIC_KEY="",
)

from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.ext.compiler import compiles


@compiles(JSONB, "sqlite")
def _jsonb_en_sqlite(*args, **kwargs):
    return "JSON"


from fastapi.testclient import TestClient

from bot.api import routes
from bot.core import limites
from bot.database import SessionLocal, engine
from bot.main import app
from shared.models import Base


SESION_WEB = "3f0c9a52-6d1e-4b7a-9c3d-2a8f5e1b7c40"


class Llamadas(list):
    """Mensajes de cada llamada al LLM, más lo que se pidió y el estado del pool en ese momento."""

    def __init__(self):
        super().__init__()
        self.parametros = []
        self.conexiones_en_uso = []


@pytest.fixture
def llm(monkeypatch):
    """Reemplaza el LLM y guarda los mensajes (sin el system prompt) de cada llamada."""
    llamadas = Llamadas()

    async def create(**kwargs):
        llamadas.parametros.append(kwargs)
        llamadas.conexiones_en_uso.append(engine.pool.checkedout())
        llamadas.append([(m["role"], m["content"]) for m in kwargs["messages"] if m["role"] != "system"])
        await asyncio.sleep(0)
        respuesta = SimpleNamespace(content=f"respuesta {len(llamadas)}")
        return SimpleNamespace(choices=[SimpleNamespace(message=respuesta)])

    cliente = SimpleNamespace(chat=SimpleNamespace(completions=SimpleNamespace(create=create)))
    monkeypatch.setattr(routes.bot, "client", cliente)
    return llamadas


@pytest.fixture(autouse=True)
def base_limpia():
    Base.metadata.drop_all(bind=engine)
    Base.metadata.create_all(bind=engine)
    limites.reiniciar()


@pytest.fixture
def db():
    sesion = SessionLocal()
    yield sesion
    sesion.close()


@pytest.fixture
def web():
    client = TestClient(app)
    return lambda texto, sesion=SESION_WEB: client.post(
        "/api/chat-web", json={"session_id": sesion, "mensaje": texto}
    )


@pytest.fixture
def whatsapp(monkeypatch):
    """Procesa uno o varios mensajes seguidos del mismo número, sin esperar los 5 s reales."""
    dormir = asyncio.sleep

    async def dormir_poco(segundos, *args, **kwargs):
        await dormir(min(segundos, 0.3))

    async def no_enviar(numero, texto):
        pass

    monkeypatch.setattr(routes, "asyncio", SimpleNamespace(sleep=dormir_poco, gather=asyncio.gather))
    monkeypatch.setattr(routes, "enviar_mensaje_whatsapp", no_enviar)

    async def no_marcar(whatsapp_message_id):
        pass

    monkeypatch.setattr(routes, "marcar_escribiendo", no_marcar, raising=False)
    contador = []

    def enviar(*textos, numero="5493430000001"):
        async def uno(texto, indice, espera):
            await dormir(espera)
            await routes.procesar_whatsapp_background(numero, texto, f"wamid.{indice}")

        async def todos():
            tareas = []
            for posicion, texto in enumerate(textos):
                contador.append(1)
                tareas.append(uno(texto, len(contador), posicion * 0.05))
            await asyncio.gather(*tareas)

        asyncio.run(todos())

    return enviar
