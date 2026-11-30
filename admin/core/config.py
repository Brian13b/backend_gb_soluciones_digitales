import os
from typing import List
 
class Settings:
    DATABASE_URL: str = os.getenv("DATABASE_URL")
    
    SECRET_KEY: str = os.getenv("SECRET_KEY")
    ALGORITHM: str = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 960  
    
    API_TITLE: str = "GB Admin Panel API"
    API_VERSION: str = "1.0.0"
    
    # CORS
    CORS_ORIGINS: List[str] = [
        "http://localhost:3000",
        "http://localhost:5173",
        "https://admin.gbsolucionesdigitales.com.ar"
    ]
    
    ENVIRONMENT: str = os.getenv("API_ENV", "development")

    # Orígenes extra (separados por coma), p. ej. la URL de Vercel del admin
    CORS_ORIGINS += [o.strip() for o in os.getenv("EXTRA_CORS_ORIGINS", "").split(",") if o.strip()]

    # Web Push (VAPID). Generar con: python -m admin.scripts.generate_vapid
    VAPID_PUBLIC_KEY: str = os.getenv("VAPID_PUBLIC_KEY", "")
    VAPID_PRIVATE_KEY: str = os.getenv("VAPID_PRIVATE_KEY", "")
    VAPID_SUBJECT: str = os.getenv("VAPID_SUBJECT", "mailto:admin@gbsolucionesdigitales.com.ar")
 
if not Settings.SECRET_KEY:
    raise RuntimeError("SECRET_KEY no está configurada")

settings = Settings()