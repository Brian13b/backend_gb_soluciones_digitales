"""Envío de notificaciones Web Push a los dispositivos suscriptos del admin.

Se usa desde el bot (nuevo lead) y desde el admin (endpoint de prueba).
Si las claves VAPID no están configuradas, no hace nada.
"""
import json
import logging
import os
import threading

from shared.models import PushSubscription

logger = logging.getLogger(__name__)

VAPID_PRIVATE_KEY = os.getenv("VAPID_PRIVATE_KEY", "")
VAPID_SUBJECT = os.getenv("VAPID_SUBJECT", "mailto:admin@gbsolucionesdigitales.com.ar")


def push_enabled() -> bool:
    return bool(VAPID_PRIVATE_KEY and os.getenv("VAPID_PUBLIC_KEY"))


def _send_all(subs: list[dict], payload: dict, session_factory) -> None:
    try:
        from pywebpush import webpush, WebPushException
    except ImportError:
        logger.warning("pywebpush no está instalado; se omiten las notificaciones push")
        return

    dead_endpoints = []
    data = json.dumps(payload)
    for sub in subs:
        try:
            webpush(
                subscription_info={
                    "endpoint": sub["endpoint"],
                    "keys": {"p256dh": sub["p256dh"], "auth": sub["auth"]},
                },
                data=data,
                vapid_private_key=VAPID_PRIVATE_KEY,
                vapid_claims={"sub": VAPID_SUBJECT},
                ttl=60 * 60 * 12,
            )
        except WebPushException as exc:
            status = getattr(exc.response, "status_code", None)
            if status in (404, 410):
                dead_endpoints.append(sub["endpoint"])
            else:
                logger.error("Fallo al enviar push: %s", exc)
        except Exception as exc:  # no romper el flujo del bot por una notificación
            logger.error("Error inesperado enviando push: %s", exc)

    if dead_endpoints:
        db = session_factory()
        try:
            db.query(PushSubscription).filter(PushSubscription.endpoint.in_(dead_endpoints)).delete(
                synchronize_session=False
            )
            db.commit()
        finally:
            db.close()


def send_push(db, session_factory, title: str, body: str, url: str = "/", tag: str | None = None) -> int:
    """Dispara la notificación en un hilo aparte (no bloquea la respuesta). Devuelve nº de destinatarios."""
    if not push_enabled():
        return 0
    subs = [
        {"endpoint": s.endpoint, "p256dh": s.p256dh, "auth": s.auth}
        for s in db.query(PushSubscription).all()
    ]
    if not subs:
        return 0
    payload = {"title": title, "body": body, "url": url, "tag": tag}
    threading.Thread(target=_send_all, args=(subs, payload, session_factory), daemon=True).start()
    return len(subs)


def notify_new_lead(db, session_factory, conversation, contact) -> None:
    """Notifica que una conversación pasó a tener datos de contacto."""
    try:
        quien = contact.name or contact.phone or contact.email or "Nuevo contacto"
        canal = "WhatsApp" if conversation.channel == "whatsapp" else "la web"
        send_push(
            db,
            session_factory,
            title="Nuevo lead 🎯",
            body=f"{quien} escribió desde {canal}",
            url=f"/conversaciones?id={conversation.id}",
            tag=f"lead-{conversation.id}",
        )
    except Exception as exc:
        logger.error("No se pudo notificar el lead: %s", exc)
