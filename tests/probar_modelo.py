"""Prueba real contra el proveedor configurado, con la clave del .env (3 mensajes inventados).

Uso, desde la raíz del proyecto:  python tests/probar_modelo.py
No toca la base de datos ni WhatsApp.
"""
import asyncio
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.stdout.reconfigure(encoding="utf-8")

from bot.bot_logic import BotLogic

ERROR = "Hubo un error al procesar tu consulta."


async def main() -> int:
    bot = BotLogic()
    if not bot.client:
        print("No hay LLM_API_KEY en el .env")
        return 1

    historial = []
    for mensaje in ["Hola", "Vendo ropa por Instagram y quiero una web propia", "¿Cuánto sale?"]:
        inicio = time.perf_counter()
        salida = await bot.procesar(mensaje, history=list(historial))
        print(f"\nUsuario: {mensaje}\nBot ({time.perf_counter() - inicio:.1f} s): {salida['respuesta']}")
        print(f"Contacto extraído: {salida['extracted_contact'] or 'nada'}")
        if salida["respuesta"] == ERROR:
            print("\nFALLÓ: no despliegues todavía. El motivo está en la línea 'Error de conexión'.")
            return 1
        historial += [{"role": "user", "content": mensaje}, {"role": "assistant", "content": salida["respuesta"]}]

    print("\nOK: el modelo acepta los parámetros.")
    return 0


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
