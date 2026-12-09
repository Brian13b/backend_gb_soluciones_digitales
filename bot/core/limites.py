"""Límite de mensajes web por IP.

El cupo del LLM es compartido entre todos los clientes: sin esto, una sola persona puede
agotarlo cambiando de sesión. Vive en memoria porque el bot corre en un solo proceso;
se reinicia con cada despliegue.
"""
import time

MAX_POR_MINUTO = 6
MAX_POR_DIA = 60
_DIA = 24 * 3600

_pedidos: dict[str, list[float]] = {}


def permitir(clave: str) -> bool:
    """Registra el pedido y dice si entra en el límite. Los rechazados no se cuentan."""
    ahora = time.monotonic()
    if len(_pedidos) > 10_000:  # descarta claves viejas para que la memoria no crezca sin fin
        for vieja in [k for k, marcas in _pedidos.items() if ahora - marcas[-1] >= _DIA]:
            del _pedidos[vieja]

    marcas = [t for t in _pedidos.get(clave, []) if ahora - t < _DIA]
    permitido = len(marcas) < MAX_POR_DIA and sum(ahora - t < 60 for t in marcas) < MAX_POR_MINUTO
    if permitido:
        marcas.append(ahora)
        _pedidos[clave] = marcas
    return permitido


def reiniciar():
    _pedidos.clear()
