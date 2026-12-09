import asyncio
import logging
from contextlib import asynccontextmanager
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from bot.core.config import settings
from bot.database import engine
from shared.models import Base
from bot.api.routes import router, recuperar_pendientes

logging.basicConfig(level=settings.LOG_LEVEL, format="%(asctime)s %(levelname)s %(name)s: %(message)s")

Base.metadata.create_all(bind=engine)

@asynccontextmanager
async def lifespan(app: FastAPI):
    tarea = asyncio.create_task(recuperar_pendientes())
    yield
    tarea.cancel()

app = FastAPI(title="GB Soluciones Digitales - API", lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["https://www.gbsolucionesdigitales.com.ar", "https://gbsolucionesdigitales.com.ar"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(router, prefix="/api")

@app.get("/health")
async def health():
    return {"status": "ok"}