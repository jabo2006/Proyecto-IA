# -*- coding: utf-8 -*-
"""
main.py
-------
Punto de entrada de la aplicación. Ejecutar con:

    python main.py

Opcional (lo usamos para sacar las capturas de la memoria):

    python main.py --captura salida.png ORIGEN DESTINO HH:MM [--cerrada ESTACION] [--movilidad]
"""

import sys

import interfaz


def main():
    """Abre la ventana de la aplicación (y, en modo captura, guarda una imagen y se cierra)."""
    interfaz.activar_alta_resolucion()
    app = interfaz.AppMetro()

    app.mainloop()


if __name__ == "__main__":
    main()
