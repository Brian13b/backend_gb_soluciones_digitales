from fastapi import FastAPI
from sqlalchemy import text
from fastapi.middleware.cors import CORSMiddleware
from admin.api.routes import auth, conversations, contact_attempts, stats, clients, projects, push, quotes, tasks, transactions
from admin.database import engine
from shared.models import Base
from admin.core.config import settings
 
# Crear tablas
Base.metadata.create_all(bind=engine)

# create_all no altera tablas existentes: agregamos a mano las columnas nuevas (idempotente)
_NEW_COLUMNS = (
    ("quotes", "summary", "TEXT"),
    ("quotes", "scope", "TEXT"),
    ("quotes", "roles", "TEXT"),
    ("quotes", "schedule", "TEXT"),
    ("quotes", "support_months", "INTEGER"),
    ("quotes", "client_pays_hosting", "BOOLEAN NOT NULL DEFAULT false"),
    ("quotes", "selected_package_id", "UUID"),
    ("quote_items", "is_optional", "BOOLEAN NOT NULL DEFAULT false"),
)
with engine.begin() as _conn:
    for _table, _col, _type in _NEW_COLUMNS:
        _conn.execute(text(f"ALTER TABLE {_table} ADD COLUMN IF NOT EXISTS {_col} {_type}"))
 
# FastAPI app
app = FastAPI(title=settings.API_TITLE, version=settings.API_VERSION)
 
# CORS
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.CORS_ORIGINS,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)
 
# Incluir rutas
app.include_router(auth.router, prefix="/api/auth", tags=["Auth"])
app.include_router(conversations.router, prefix="/api", tags=["Conversations"])
app.include_router(contact_attempts.router, prefix="/api", tags=["Contact Attempts"])
app.include_router(stats.router, prefix="/api", tags=["Stats"])
app.include_router(clients.router, prefix="/api", tags=["Clients"])
app.include_router(projects.router, prefix="/api", tags=["Projects"])
app.include_router(push.router, prefix="/api", tags=["Push"])
app.include_router(quotes.router, prefix="/api", tags=["Quotes"])
app.include_router(tasks.router, prefix="/api", tags=["Tasks"])
app.include_router(transactions.router, prefix="/api", tags=["Transactions"])
 
@app.get("/health")
def health():
    return {"status": "ok"}
 
if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=8001)