# -*- coding: utf-8 -*-
"""
motor.py
--------
La "lógica" del proyecto: carga los datos, construye el grafo del metro con
networkx y busca el mejor trayecto con el algoritmo A* (programado por
nosotros, siguiendo las transparencias de la asignatura).

Idea general del modelo
=======================
* Cada NODO del grafo es una pareja (estación, línea). Por ejemplo,
  Cuauhtémoc tiene dos nodos: "Cuauhtémoc|L1" y "Cuauhtémoc|L2".
  Así un transbordo es simplemente pasar de un nodo a otro de la misma
  estación, y podemos ponerle su propio coste.
* Hay dos tipos de ARISTAS:
    - "viaje": entre dos estaciones seguidas de la misma línea. Su coste son
      los minutos que tarda el tren según la tabla de horarios.
    - "transbordo": entre las dos líneas de una estación de correspondencia.
      Su coste es el tiempo andando + el tiempo medio esperando el tren de la
      línea nueva (la mitad del intervalo entre trenes a esa hora).
* g(n) = minutos acumulados desde el origen hasta n (incluida la espera inicial).
* h(n) = distancia en línea recta desde n hasta el destino / velocidad máxima
  observada en la red, más el coste mínimo de un transbordo si la línea de n
  no pasa por el destino. Nunca sobreestima (y es consistente), así que A*
  encuentra el óptimo.
"""

import csv
import heapq
import math
import os

import networkx as nx

CARPETA_DATOS = os.path.join(os.path.dirname(os.path.abspath(__file__)), "datos")

# Colores oficiales aproximados de cada línea (los usamos en la interfaz)
COLORES_LINEA = {1: "#F2B01E", 2: "#3DAE4A", 3: "#E8532B"}

# Estimaciones propias (no hay datos publicados). Las fija el programa, el usuario no las toca.
TRANSBORDO_ANDANDO_MIN = 3.0      # minutos andando entre andenes en un transbordo
FACTOR_MOVILIDAD_REDUCIDA = 2.0   # con movilidad reducida, el tramo andando cuesta el doble

RADIO_TIERRA_KM = 6371.0


# --------------------------------------------------------------------------
# 1) Lectura de datos
# --------------------------------------------------------------------------

def _leer_csv(nombre):
    """Lee un CSV de la carpeta datos/ y lo devuelve como lista de diccionarios."""
    with open(os.path.join(CARPETA_DATOS, nombre), encoding="utf-8", newline="") as f:
        return list(csv.DictReader(f))


# Basicamente con el bucle for mete todo lo del archivo csv en un array y luego de ese array lo 
# va metiendo a un diccionario para que sea más fácil acceder a cada campo
def cargar_estaciones():
    """Devuelve {estacion: {'lat', 'lon', 'municipio', 'lineas', 'subterranea'}}."""
    estaciones = {}
    for fila in _leer_csv("estaciones.csv"):
        estaciones[fila["estacion"]] = {
            "lat": float(fila["latitud"]),
            "lon": float(fila["longitud"]),
            "municipio": fila["municipio"],
            "lineas": [int(x) for x in fila["lineas"].split("-")],
            "subterranea": fila["subterranea"] == "si",
        }
    return estaciones

# Igual que en cargar_estaciones, pero con el csv de los tramos en vez de el de las estaciones
def cargar_tramos():
    """Devuelve una lista de (linea, desde, hasta, minutos)."""
    return [(int(f["linea"]), f["desde"], f["hasta"], float(f["minutos"]))
            for f in _leer_csv("tramos.csv")]

# Igual
def cargar_frecuencias():
    """Devuelve {linea: [(desde_min, hasta_min, minutos_entre_trenes), ...]}."""
    frecuencias = {}
    for f in _leer_csv("frecuencias.csv"):
        tramo = (hora_a_minutos(f["desde"]), hora_a_minutos(f["hasta"]),
                 float(f["minutos_entre_trenes"]))
        frecuencias.setdefault(int(f["linea"]), []).append(tramo)
    return frecuencias


def hora_a_minutos(texto):
    """'14:35' -> 875 (minutos desde las 00:00)."""
    h, m = texto.strip().split(":")
    return int(h) * 60 + int(m)


def minutos_a_hora(minutos):
    """875.4 -> '14:35' (si pasa de medianoche vuelve a empezar)."""
    minutos = int(math.floor(minutos + 0.5)) % (24 * 60)
    return f"{minutos // 60:02d}:{minutos % 60:02d}"


# --------------------------------------------------------------------------
# 2) Utilidades geográficas
# --------------------------------------------------------------------------

# Esto es calcular la distancia pero con una formula teniendo en cuenta que la Tierra es esférica
# (esto lo podemos meter en el uso de IA, que le hemos pedido la fórmula)
def distancia_km(lat1, lon1, lat2, lon2):
    """Distancia en línea recta sobre la Tierra (fórmula del haversine), en km."""
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp = p2 - p1
    dl = math.radians(lon2 - lon1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * RADIO_TIERRA_KM * math.asin(math.sqrt(a))


# --------------------------------------------------------------------------
# 3) Construcción del grafo con networkx
# --------------------------------------------------------------------------

def nombre_nodo(estacion, linea):
    """Nombre del nodo del grafo, p. ej. «Cuauhtémoc|L1»."""
    return f"{estacion}|L{linea}"


class RedMetro:
    """Guarda el grafo del metro y todo lo necesario para buscar rutas."""

    def __init__(self):
        self.estaciones = cargar_estaciones()
        self.tramos = cargar_tramos()
        self.frecuencias = cargar_frecuencias()
        self.orden_lineas = self._ordenar_lineas()
        self.grafo = nx.DiGraph()   # dirigido porque el transbordo depende de a qué línea entras
        self._construir_grafo()
        self.velocidad_max = self._calcular_velocidad_maxima()

    # ---- construcción ----
    # Esto lo ordena en el orden que viene en el csv
    def _ordenar_lineas(self):
        """Lista ordenada de estaciones de cada línea (los tramos del CSV van en orden)."""
        orden = {}
        for linea, a, b, _ in self.tramos:
            lista = orden.setdefault(linea, [a])
            lista.append(b)
        return orden

    def direccion(self, linea, desde, hasta):
        """Estación final hacia la que va el tren (lo que pone en el cartel del andén)."""
        lista = self.orden_lineas[linea]
        return lista[-1] if lista.index(hasta) > lista.index(desde) else lista[0]

    # El primer bucle for mete los nodos, el segundo bucle for las aristas y el tercer bucle for las aristas de transbordo
    # que es una arista normal pero que la distancia es 0 (luego se le suman 3 minutos de tiempo que es lo que se estima en hacer un transbordo)
    def _construir_grafo(self):
        # Un nodo por cada pareja (estación, línea)
        for estacion, info in self.estaciones.items():
            for linea in info["lineas"]:
                self.grafo.add_node(nombre_nodo(estacion, linea), estacion=estacion,
                                    linea=linea, lat=info["lat"], lon=info["lon"])

        # Aristas de viaje en los dos sentidos (los horarios dan el mismo tiempo en ambos)
        for linea, a, b, minutos in self.tramos:
            km = distancia_km(self.estaciones[a]["lat"], self.estaciones[a]["lon"],
                              self.estaciones[b]["lat"], self.estaciones[b]["lon"])
            for u, v in ((a, b), (b, a)):
                self.grafo.add_edge(nombre_nodo(u, linea), nombre_nodo(v, linea),
                                    tipo="viaje", linea=linea, minutos=minutos, km=km)

        # Aristas de transbordo entre las líneas de una misma estación
        for estacion, info in self.estaciones.items():
            for l1 in info["lineas"]:
                for l2 in info["lineas"]:
                    if l1 != l2:
                        self.grafo.add_edge(nombre_nodo(estacion, l1), nombre_nodo(estacion, l2),
                                            tipo="transbordo", linea=l2, minutos=0.0, km=0.0)

    # Calcula la velocidad media de cada parada (km/min) y devuelve el valor máximo que consigue
    def _calcular_velocidad_maxima(self):
        """Mayor velocidad (km/min) en línea recta de todos los tramos.

        Dividir entre la velocidad MÁXIMA garantiza que h nunca se pasa del coste real."""
        return max(d["km"] / d["minutos"] for _, _, d in self.grafo.edges(data=True)
                   if d["tipo"] == "viaje")

    # ---- horarios ----
    # Esto es para las estaciones cerradas, si esta cerrada no devuelve una frecuencia
    def frecuencia(self, linea, minuto_del_dia):
        """Minutos entre trenes de una línea a una hora dada (None si no hay servicio)."""
        for desde, hasta, cada in self.frecuencias[linea]:
            if desde <= minuto_del_dia < hasta:
                return cada
        return None

    def hay_servicio(self, minuto_del_dia):
        """True si a esa hora hay trenes según la tabla de horarios (de 05:00 a 23:55)."""
        primero = min(d for tramos in self.frecuencias.values() for d, _, _ in tramos)
        ultimo = max(h for tramos in self.frecuencias.values() for _, h, _ in tramos)
        return primero <= minuto_del_dia < ultimo

    def espera_media(self, linea, minuto_del_dia):
        """Si llegas al andén al azar, esperas de media la mitad del intervalo entre trenes."""
        cada = self.frecuencia(linea, minuto_del_dia)
        if cada is None:                       # fuera de horario: usamos el peor caso de la tabla
            cada = max(c for _, _, c in self.frecuencias[linea])
        return cada / 2.0

    # ---- costes y heurística ----
    # Si ya vas en el tren, simplemente devuelve el tiempo que se tarda de una estación a otra
    # Si es un transbordo, suma el tiempo que esperas de media, lo que tardas en andar, y lo que tarda el tren
    # en recorrer esa arista
    def coste_arista(self, u, v, opciones):
        """Coste en minutos de ir de u a v (es lo que se suma a g(n))."""
        datos = self.grafo.edges[u, v]
        if datos["tipo"] == "viaje":
            return datos["minutos"]

        # Es un transbordo: andar + esperar el tren de la nueva línea
        andar = opciones["transbordo_min"]
        if opciones["movilidad_reducida"]:
            andar *= FACTOR_MOVILIDAD_REDUCIDA
        esperar = self.espera_media(datos["linea"], opciones["hora_salida"])
        return andar + esperar

    def coste_minimo_transbordo(self, opciones):
        """Lo menos que puede costar UN transbordo cualquiera a la hora elegida."""
        andar = opciones["transbordo_min"]
        if opciones["movilidad_reducida"]:
            andar *= FACTOR_MOVILIDAD_REDUCIDA
        esperar = min(self.espera_media(linea, opciones["hora_salida"]) for linea in self.frecuencias)
        return andar + esperar

    # La heurística lo que calcula es que si te vas a tirar más tiempo esperando al tren y haciendo un transbordo
    # en una estación que lo que vas a tardar en hacer el recorrido entero, no te merece la pena ir por ahí y va por
    # otro sitio, básicamente establece un tiempo límite que te puedes quedar esperando en una estación para ver si eliges otro camino
    def heuristica(self, nodo, destino, opciones):
        """h(n): estimación optimista de lo que falta para llegar al destino.

        * "ninguna": h = 0 (el A* se convierte en búsqueda de coste uniforme).
        * "recta": distancia en línea recta al destino / velocidad máxima de la red.
        * "recta_transbordo" (por defecto): lo mismo, y además, si la línea del nodo NO
          pasa por el destino, sumamos el coste mínimo de un transbordo, porque
          seguro que habrá que hacer al menos uno."""
        tipo = opciones.get("heuristica", "recta_transbordo")
        if tipo == "ninguna":
            return 0.0
        a = self.grafo.nodes[nodo]
        b = self.estaciones[destino]
        h = distancia_km(a["lat"], a["lon"], b["lat"], b["lon"]) / self.velocidad_max
        if tipo == "recta_transbordo" and a["linea"] not in b["lineas"]:
            h += self.coste_minimo_transbordo(opciones)
        return h


# --------------------------------------------------------------------------
# 4) Algoritmo A* (con lista ABIERTA y lista CERRADA, como en clase)
# --------------------------------------------------------------------------

# Esto es lo que aparece en la presentación de búsqueda informada

def opciones_por_defecto():
    """Opciones del cálculo. La interfaz cambia la hora, la movilidad y las estaciones cerradas."""
    return {
        "hora_salida": hora_a_minutos("08:00"),
        "movilidad_reducida": False,
        "transbordo_min": TRANSBORDO_ANDANDO_MIN,
        "heuristica": "recta_transbordo",   # "recta_transbordo", "recta" o "ninguna" (h = 0)
        "cerradas": set(),                  # estaciones cerradas: el tren pasa sin parar
    }


def a_estrella(red, origen, destino, opciones=None):
    """Busca el mejor trayecto entre dos ESTACIONES con A*.

    Devuelve un diccionario con el camino, los costes y la traza de la búsqueda
    (qué nodo se expandió en cada paso y con qué f, g y h)."""
    if opciones is None:
        opciones = opciones_por_defecto()
    if origen not in red.estaciones or destino not in red.estaciones:
        raise ValueError("Estación de origen o destino desconocida")
    cerradas = opciones.get("cerradas", set())
    if destino in cerradas and origen in cerradas:
        raise ValueError("El origen y el destino del trayecto están marcados como cerrados")
    if origen in cerradas:
        raise ValueError(f"La estación {origen} (origen) está marcada como cerrada") 
    if destino in cerradas:
        raise ValueError(f"La estación {destino} (destino) está marcada como cerrada")
    

    # Caso trivial: ya estamos en el destino
    if origen == destino:
        return {"encontrado": True, "camino": [nombre_nodo(origen, red.estaciones[origen]["lineas"][0])],
                "coste": 0.0, "minutos": 0.0, "traza": [], "expandidos": 0, "generados": 0}

    abierta = []          # montículo con tuplas (f, h, contador, nodo)
    g = {}                # mejor g encontrado hasta ahora para cada nodo
    padre = {}            # para reconstruir el camino al final
    cerrada = set()       # nodos ya expandidos
    traza = []            # orden en que se expanden los nodos (para las pruebas y la memoria)
    contador = 0          # desempata nodos con la misma f (el primero en entrar sale antes)
    generados = 0

    # Nodos iniciales: una entrada por cada línea que pasa por el origen.
    # Su g es la espera media del primer tren de esa línea.
    for linea in red.estaciones[origen]["lineas"]:
        n = nombre_nodo(origen, linea)
        g[n] = red.espera_media(linea, opciones["hora_salida"])
        padre[n] = None
        h = red.heuristica(n, destino, opciones)
        heapq.heappush(abierta, (g[n] + h, h, contador, n))
        contador += 1
        generados += 1

    while abierta:
        f, h, _, actual = heapq.heappop(abierta)
        if actual in cerrada:
            continue      # ya lo habíamos sacado con un g mejor (entrada antigua del montículo)

        # Apuntamos el paso para la traza
        traza.append({
            "paso": len(traza) + 1,
            "nodo": actual,
            "g": g[actual],
            "h": h,
            "f": f,
            "abierta": sorted((round(e[0], 2), e[3]) for e in abierta if e[3] not in cerrada)[:6],
        })

        # ¿Es meta? (cualquier línea de la estación destino nos vale)
        if red.grafo.nodes[actual]["estacion"] == destino:
            camino = []
            n = actual
            while n is not None:
                camino.append(n)
                n = padre[n]
            camino.reverse()
            return {"encontrado": True, "camino": camino, "coste": g[actual],
                    "minutos": g[actual], "traza": traza,
                    "expandidos": len(traza), "generados": generados}

        cerrada.add(actual)

        # Expandimos: miramos todos los vecinos
        for vecino in red.grafo.successors(actual):
            if vecino in cerrada:
                continue
            if (red.grafo.edges[actual, vecino]["tipo"] == "transbordo"
                    and red.grafo.nodes[actual]["estacion"] in cerradas):
                continue   # estación cerrada: el tren pasa sin parar, así que no se puede transbordar aquí
            coste = red.coste_arista(actual, vecino, opciones)
            nuevo_g = g[actual] + coste
            if vecino not in g or nuevo_g < g[vecino]:
                # Hemos encontrado un camino mejor hasta 'vecino': lo actualizamos
                g[vecino] = nuevo_g
                padre[vecino] = actual
                h_vecino = red.heuristica(vecino, destino, opciones)
                heapq.heappush(abierta, (nuevo_g + h_vecino, h_vecino, contador, vecino))
                contador += 1
                generados += 1

    return {"encontrado": False, "camino": [], "coste": math.inf, "minutos": math.inf,
            "traza": traza, "expandidos": len(traza), "generados": generados}


# --------------------------------------------------------------------------
# 5) Pasar el camino a un itinerario legible
# --------------------------------------------------------------------------

# Esto coge los nodos por los que ha ido pasando el algoritmo A* y lo hace legible, como un metodo toString pero que en vez de un string devuelve 
# un diccionario con todo el trayecto estructurado
def describir_trayecto(red, resultado, opciones):
    """Convierte la lista de nodos en pasos legibles para el itinerario de la interfaz:
    la espera inicial, los tramos en tren (con la hora de paso por cada parada) y los
    transbordos (con su tiempo andando y de espera)."""
    camino = resultado["camino"]
    if not camino:
        return {"pasos": [], "transbordos": 0, "paradas": 0, "km": 0.0}

    primero = camino[0]
    linea_ini = red.grafo.nodes[primero]["linea"]
    pasos = [{
        "tipo": "espera",
        "texto": f"Espera media del tren de la Línea {linea_ini} en "
                 f"{red.grafo.nodes[primero]['estacion']}",
        "minutos": red.espera_media(linea_ini, opciones["hora_salida"]),
        "linea": linea_ini,
    }]

    transbordos, paradas, km = 0, 0, 0.0
    tramo_actual = None
    reloj = pasos[0]["minutos"]      # minutos desde la hora de salida (ya contamos la espera inicial)
    for u, v in zip(camino, camino[1:]):
        datos = red.grafo.edges[u, v]
        if datos["tipo"] == "viaje":
            km += datos["km"]
            paradas += 1
            if tramo_actual is None:
                est_u = red.grafo.nodes[u]["estacion"]
                tramo_actual = {"tipo": "viaje", "linea": datos["linea"],
                                "direccion": red.direccion(datos["linea"], est_u,
                                                           red.grafo.nodes[v]["estacion"]),
                                "estaciones": [est_u], "horas": [reloj], "minutos": 0.0}
            reloj += datos["minutos"]
            tramo_actual["estaciones"].append(red.grafo.nodes[v]["estacion"])
            tramo_actual["horas"].append(reloj)       # minuto en que el tren llega a esa parada
            tramo_actual["minutos"] += datos["minutos"]
        else:
            if tramo_actual:
                pasos.append(_cerrar_tramo(tramo_actual))
                tramo_actual = None
            transbordos += 1
            coste = red.coste_arista(u, v, opciones)
            pasos.append({"tipo": "transbordo", "linea": datos["linea"], "minutos": coste,
                          "estacion": red.grafo.nodes[u]["estacion"],
                          "andar": coste - red.espera_media(datos["linea"], opciones["hora_salida"]),
                          "esperar": red.espera_media(datos["linea"], opciones["hora_salida"]),
                          "texto": f"Transbordo en {red.grafo.nodes[u]['estacion']}: de la "
                                   f"Línea {red.grafo.nodes[u]['linea']} a la Línea {datos['linea']}"})
            reloj += coste
    if tramo_actual:
        pasos.append(_cerrar_tramo(tramo_actual))

    # km = suma de distancias en línea recta entre paradas (solo se usa en las pruebas)
    return {"pasos": pasos, "transbordos": transbordos, "paradas": paradas, "km": km}

def _cerrar_tramo(tramo):
    """Añade al tramo un texto resumen, p. ej. «Línea 1: Talleres → Félix U. Gómez (13 estaciones)»."""
    n = len(tramo["estaciones"]) - 1
    tramo["texto"] = (f"Línea {tramo['linea']}: {tramo['estaciones'][0]} → "
                      f"{tramo['estaciones'][-1]} ({n} {'estación' if n == 1 else 'estaciones'})")
    return tramo
