# Metrorrey - Planificador de trayectos con A*

Práctica de Inteligencia Artificial. Grupo 207 (clase 5S2MB).

Aplicación de escritorio que calcula el trayecto óptimo (el más rápido) entre dos
estaciones de las líneas 1, 2 y 3 del metro de Monterrey (Metrorrey) con el
algoritmo de búsqueda A\*. El algoritmo trabaja por dentro y el usuario solo
elige origen, destino, hora y, si quiere, movilidad reducida o estaciones cerradas.

## Requisitos

* Python 3.10 o superior (probado con Python 3.12.11 en Windows 11).
* Librerías: `networkx` y `matplotlib` (ver `requirements.txt`).
  `tkinter` viene incluido con Python.

## Instalación y ejecución

En Windows (PowerShell), dentro de la carpeta:

```powershell
python -m venv .venv
.venv\Scripts\pip install -r requirements.txt
.venv\Scripts\python.exe main.py
```

En Linux / macOS:

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
python main.py
```

Otros scripts:

* `python pruebas.py` : pruebas automáticas: consistencia de las heurísticas,
  comparación de nuestro A* con Dijkstra de networkx en las 1406 parejas de
  estaciones, nodos expandidos con cada heurística, ejemplos de rutas y en
  cuántas parejas cambia la ruta según la hora, la movilidad o un cierre.
  Guarda la salida en `resultados_pruebas.txt`.
* `python preparar_datos.py` : regenera `datos/estaciones.csv` a partir de los
  CSV originales de paradas de Metrorrey, que no se incluyen en el repositorio:
  hay que descargarlos del catálogo de datos abiertos (ver «Fuentes de datos») y
  ponerlos en la carpeta padre. No hace falta ejecutarlo porque el CSV ya se
  entrega generado.

## Estructura

 `main.py` : Punto de entrada: abre la ventana de la aplicación. 
 `interfaz.py` : Interfaz gráfica: tkinter + mapa dibujado con networkx y matplotlib. 
 `motor.py` : Datos, grafo de networkx, coste g(n), heurística h(n), algoritmo A* e itinerario. 
 `pruebas.py` : Pruebas automáticas. 
 `preparar_datos.py` : Extrae las coordenadas de las estaciones de los datos abiertos. 
 `datos/estaciones.csv` : 38 estaciones con coordenadas (datos abiertos STC Metrorrey). 
 `datos/tramos.csv` : Minutos entre estaciones consecutivas (tablas de horarios). 
 `datos/frecuencias.csv` : Minutos entre trenes por franja horaria (tablas de horarios). 
 `resultados_pruebas.txt` : Última salida de `pruebas.py`.

## Cómo se usa

1. Elige origen y destino en los desplegables, o haz clic en el mapa:
   clic izquierdo = origen, clic derecho = destino. Al pasar el ratón por el
   mapa, la barra de abajo indica la estación más cercana.
2. Elige la hora de salida y, si hace falta, marca «Movilidad reducida».
   El tiempo andando de cada transbordo lo añade el programa automáticamente.
3. Opcional: marca estaciones cerradas (Ctrl+clic para varias). El tren pasa
   sin parar por ellas, así que no se puede subir, bajar ni transbordar allí.
4. Pulsa "Calcular trayecto". Verás:
   * el resumen: tiempo total, hora de llegada, transbordos y paradas;
   * el itinerario parada a parada, con la hora aproximada de paso por cada
     estación, la dirección del tren y los transbordos;
   * el camino resaltado en el mapa.
5. Con la barra del mapa puedes volver a la vista inicial, ampliar (lupa) y
   desplazar el plano.

Los datos, supuestos y cálculos del modelo (g(n), h(n) y A*) están explicados
en la memoria de la práctica.

## Fuentes de datos

**Oficiales** (coordenadas de las estaciones, ficheros CSV/GPKG de paradas y recorridos):

* https://catalogodatos.nl.gob.mx/
* https://catalogodatos.nl.gob.mx/organization/metrorrey
* https://catalogodatos.nl.gob.mx/dataset/paradas-y-recorridos-2025-2026-stcmetrorrey
* https://catalogodatos.nl.gob.mx/dataset/paradas-oficiales-stc-metrorrey
* https://www.metrorrey.mx/
* https://www.nl.gob.mx/

**Complementarias** (horarios, frecuencias y tiempos entre estaciones):

* https://movilidadmonterrey.com/wp-content/uploads/2023/05/METRORREY_Mapa_Horariospdf.pdf
* https://metromonterrey.com/wp-content/uploads/2022/07/Horario_Metro_Monterrey_Linea_3.pdf
* https://appassets.mvtdev.com/map/188/l/3081/151726044.pdf
* https://metromonterrey.com/horario-metro-monterrey/
* https://metromonterrey.com/calcular-ruta/
* https://moovitapp.com/index/es-419/transporte_p%C3%BAblico-line-l2_l3-Monterrey-3081-853775-295062568-0

**Estimaciones propias**: 3 minutos andando por
transbordo, el doble con movilidad reducida, y espera media igual a la mitad del
intervalo entre trenes.

## Grupo 207
* Hugo Martín García (Coordinador)
* Javier Monteagudo Gómez 
* Mateo Rico Calvo de Mora
* Pablo Fernández Corrochano
* Caterina Zegarra Huzco
* María Laso Parrondo
