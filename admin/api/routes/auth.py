import time
from collections import defaultdict, deque

from fastapi import APIRouter, Depends, HTTPException, Request, status
from sqlalchemy.orm import Session

from shared.schemas import LoginRequest, TokenResponse
from shared.models import User
from admin.core.security import verify_password, create_access_token
from admin.api.deps import get_db, get_current_user

router = APIRouter()

# Rate limit de login en memoria (por IP + email). Suficiente para un único proceso;
# si el admin escala a varias instancias conviene moverlo a Redis.
MAX_ATTEMPTS = 5
WINDOW_SECONDS = 15 * 60
_failed_attempts: dict[str, deque] = defaultdict(deque)


def _client_key(request: Request, email: str) -> str:
    forwarded = request.headers.get("x-forwarded-for")
    ip = forwarded.split(",")[0].strip() if forwarded else (request.client.host if request.client else "?")
    return f"{ip}|{email.lower().strip()}"


def _check_rate_limit(key: str) -> None:
    now = time.monotonic()
    attempts = _failed_attempts[key]
    while attempts and now - attempts[0] > WINDOW_SECONDS:
        attempts.popleft()
    if len(attempts) >= MAX_ATTEMPTS:
        retry_after = int(WINDOW_SECONDS - (now - attempts[0])) + 1
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="Demasiados intentos. Probá de nuevo en unos minutos.",
            headers={"Retry-After": str(retry_after)},
        )


@router.post("/login", response_model=TokenResponse)
def login(credentials: LoginRequest, request: Request, db: Session = Depends(get_db)):
    """Login de usuario"""
    key = _client_key(request, credentials.email)
    _check_rate_limit(key)

    user = db.query(User).filter(User.email == credentials.email).first()

    if not user or not verify_password(credentials.password, user.password_hash):
        _failed_attempts[key].append(time.monotonic())
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Email o contraseña incorrectos",
        )

    if not user.is_active:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Usuario inactivo",
        )

    _failed_attempts.pop(key, None)
    access_token = create_access_token(data={"sub": str(user.id), "email": user.email})

    return TokenResponse(
        access_token=access_token,
        user_id=user.id,
        email=user.email,
    )


@router.get("/me")
def me(current_user: User = Depends(get_current_user)):
    """Valida la sesión actual (token por header Authorization)."""
    return {"valid": True, "user_id": str(current_user.id), "email": current_user.email}
