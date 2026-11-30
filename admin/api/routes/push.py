from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel
from sqlalchemy.orm import Session

from admin.api.deps import get_db, get_current_user
from admin.core.config import settings
from admin.database import SessionLocal
from shared.models import PushSubscription, User
from shared.push import send_push, push_enabled

router = APIRouter(prefix="/push", dependencies=[Depends(get_current_user)])


class SubscriptionKeys(BaseModel):
    p256dh: str
    auth: str


class SubscriptionIn(BaseModel):
    endpoint: str
    keys: SubscriptionKeys


class UnsubscribeIn(BaseModel):
    endpoint: str


@router.get("/public-key")
def public_key():
    if not settings.VAPID_PUBLIC_KEY:
        raise HTTPException(status_code=503, detail="Notificaciones push no configuradas en el servidor")
    return {"public_key": settings.VAPID_PUBLIC_KEY}


@router.post("/subscribe", status_code=201)
def subscribe(
    data: SubscriptionIn,
    request: Request,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    sub = db.query(PushSubscription).filter(PushSubscription.endpoint == data.endpoint).first()
    if sub:
        sub.user_id = current_user.id
        sub.p256dh = data.keys.p256dh
        sub.auth = data.keys.auth
    else:
        sub = PushSubscription(
            user_id=current_user.id,
            endpoint=data.endpoint,
            p256dh=data.keys.p256dh,
            auth=data.keys.auth,
            user_agent=(request.headers.get("user-agent") or "")[:500],
        )
        db.add(sub)
    db.commit()
    return {"message": "Suscripción guardada"}


@router.post("/unsubscribe")
def unsubscribe(data: UnsubscribeIn, db: Session = Depends(get_db)):
    db.query(PushSubscription).filter(PushSubscription.endpoint == data.endpoint).delete()
    db.commit()
    return {"message": "Suscripción eliminada"}


@router.post("/test")
def test_push(db: Session = Depends(get_db)):
    """Envía una notificación de prueba a todos los dispositivos suscriptos."""
    if not push_enabled():
        raise HTTPException(status_code=503, detail="Notificaciones push no configuradas en el servidor")
    sent = send_push(db, SessionLocal, "GB Admin", "Las notificaciones funcionan ✅", url="/", tag="test")
    return {"sent_to": sent}
