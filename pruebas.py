# -*- coding: utf-8 -*-
"""
pruebas.py
----------
Pruebas automáticas para comprobar que nuestro A* funciona bien.

1. Comprobamos que las heurísticas son CONSISTENTES en todas las aristas
   (h(n) <= c(n, m) + h(m)), y por tanto admisibles.
2. Para TODAS las parejas origen-destino (38 x 37) y varias configuraciones,
   comparamos el coste de nuestro A* con el de Dijkstra de networkx.
   Si coinciden siempre, nuestro A* devuelve el camino óptimo.
3. Comparamos cuántos nodos expande A* con h = 0 (coste uniforme), con la
   línea recta y con la línea recta + transbordo mínimo (la que usa la app).
4. Imprimimos unos cuantos ejemplos de rutas.
5. Contamos en cuántas parejas cambia la ruta según la hora, la movilidad
   reducida o una estación cerrada.

Todo lo que sale por pantalla se guarda también en resultados_pruebas.txt.

Uso:
    python pruebas.py
"""

import itertools
import os
import sys

import networkx as nx

import motor

SALIDA = os.path.join(os.path.dirname(os.path.abspath(__file__)), "resultados_pruebas.txt")
lineas_salida = []


def escribir(texto=""):
    """Saca el texto por pantalla y lo guarda para el fichero de resultados."""
    print(texto)
    lineas_salida.append(texto)


def coste_con_networkx(red, origen, destino, opciones):
    """Calcula el coste óptimo con Dijkstra de networkx para compararlo con nuestro A*.

    Añadimos un nodo virtual INICIO (unido a cada línea del origen con la espera
    inicial) y un nodo virtual FIN (unido desde cada línea del destino con coste 0)."""
    G = red.grafo.copy()
    for linea in red.estaciones[origen]["lineas"]:
        G.add_edge("INICIO", motor.nombre_nodo(origen, linea), tipo="inicio", linea=linea)
    for linea in red.estaciones[destino]["lineas"]:
        G.add_edge(motor.nombre_nodo(destino, linea), "FIN", tipo="fin", linea=linea)

    def peso(u, v, d):
        # Devolver None hace que networkx ignore la arista (transbordo en estación cerrada)
        if d["tipo"] == "transbordo" and G.nodes[u]["estacion"] in opciones.get("cerradas", set()):
            return None
        if d["tipo"] == "inicio":
            return red.espera_media(d["linea"], opciones["hora_salida"])
        if d["tipo"] == "fin":
            return 0.0
        return red.coste_arista(u, v, opciones)

    return nx.dijkstra_path_length(G, "INICIO", "FIN", weight=peso)


def main():
    """Ejecuta todas las pruebas. Devuelve 0 si todo va bien y 1 si hay algún fallo."""
    red = motor.RedMetro()
    escribir("=== DATOS DEL GRAFO ===")
    escribir(f"Estaciones: {len(red.estaciones)}")
    escribir(f"Nodos (estación, línea): {red.grafo.number_of_nodes()}")
    viajes = sum(1 for _, _, d in red.grafo.edges(data=True) if d["tipo"] == "viaje")
    transb = sum(1 for _, _, d in red.grafo.edges(data=True) if d["tipo"] == "transbordo")
    escribir(f"Aristas dirigidas de viaje: {viajes}   de transbordo: {transb}")
    escribir(f"Velocidad máxima en línea recta usada en h: {red.velocidad_max * 60:.2f} km/h")
    tramo_rapido = max(((u, v, d) for u, v, d in red.grafo.edges(data=True) if d["tipo"] == "viaje"),
                       key=lambda x: x[2]["km"] / x[2]["minutos"])
    escribir(f"  (tramo más rápido: {tramo_rapido[0]} -> {tramo_rapido[1]}, "
             f"{tramo_rapido[2]['km']:.3f} km en {tramo_rapido[2]['minutos']:.0f} min)")

    # ---------------- 1) Consistencia ----------------
    escribir("\n=== 1) CONSISTENCIA DE LAS HEURÍSTICAS: h(n) <= c(n,m) + h(m) en cada arista ===")
    fallos = 0
    escenarios = [("08:00", {}), ("12:00", {"hora_salida": motor.hora_a_minutos("12:00")}),
                  ("movilidad reducida", {"movilidad_reducida": True}),
                  ("transbordo 1 min", {"transbordo_min": 1.0})]
    for tipo_h in ("recta", "recta_transbordo"):
        for nombre, cambios in escenarios:
            opciones = dict(motor.opciones_por_defecto(), heuristica=tipo_h, **cambios)
            comprobaciones = fallos_aqui = 0
            peor_margen = float("inf")
            for destino in red.estaciones:
                for u, v in red.grafo.edges():
                    c = red.coste_arista(u, v, opciones)
                    margen = c + red.heuristica(v, destino, opciones) - red.heuristica(u, destino, opciones)
                    peor_margen = min(peor_margen, margen)
                    comprobaciones += 1
                    if margen < -1e-9:
                        fallos_aqui += 1
            fallos += fallos_aqui
            escribir(f"[h={tipo_h}, {nombre}] comprobaciones: {comprobaciones}, fallos: {fallos_aqui}, "
                     f"margen mínimo: {peor_margen:.4f} min")

    # ---------------- 2) Optimalidad ----------------
    escribir("\n=== 2) A* PROPIO vs DIJKSTRA DE NETWORKX (todas las parejas) ===")
    configuraciones = [
        ("08:00", {"hora_salida": motor.hora_a_minutos("08:00")}),
        ("12:00", {"hora_salida": motor.hora_a_minutos("12:00")}),
        ("18:00, movilidad reducida", {"hora_salida": motor.hora_a_minutos("18:00"),
                                       "movilidad_reducida": True}),
        ("23:00, transbordo 6 min", {"hora_salida": motor.hora_a_minutos("23:00"),
                                     "transbordo_min": 6.0}),
        ("08:00, h solo línea recta", {"heuristica": "recta"}),
        ("08:00, Cuauhtémoc cerrada", {"cerradas": {"Cuauhtémoc"}}),
    ]
    total_ok = True
    for nombre, cambios in configuraciones:
        opciones = motor.opciones_por_defecto()
        opciones.update(cambios)
        parejas = distintos = 0
        for o, d in itertools.permutations(red.estaciones, 2):
            if o in opciones["cerradas"] or d in opciones["cerradas"]:
                continue
            nuestro = motor.a_estrella(red, o, d, opciones)["coste"]
            try:
                referencia = coste_con_networkx(red, o, d, opciones)
            except nx.NetworkXNoPath:
                referencia = float("inf")
            parejas += 1
            # Iguales si coinciden (también vale "no hay camino": inf == inf) o casi coinciden
            iguales = nuestro == referencia or abs(nuestro - referencia) <= 1e-9
            if not iguales:
                distintos += 1
                escribir(f"   DIFERENCIA {o} -> {d}: A*={nuestro} networkx={referencia}")
        total_ok &= distintos == 0
        escribir(f"[{nombre}] parejas probadas: {parejas}, diferencias: {distintos}")

    # ---------------- 3) Nodos expandidos ----------------
    escribir("\n=== 3) NODOS EXPANDIDOS SEGÚN LA HEURÍSTICA (media sobre las 1406 parejas) ===")
    n = len(red.estaciones) * (len(red.estaciones) - 1)
    for hora in ("08:00", "12:00"):
        medias = {}
        for tipo_h in ("ninguna", "recta", "recta_transbordo"):
            opciones = dict(motor.opciones_por_defecto(), heuristica=tipo_h,
                            hora_salida=motor.hora_a_minutos(hora))
            total = sum(motor.a_estrella(red, o, d, opciones)["expandidos"]
                        for o, d in itertools.permutations(red.estaciones, 2))
            medias[tipo_h] = total / n
        base = medias["ninguna"]
        for tipo_h, media in medias.items():
            escribir(f"[{hora}] h = {tipo_h:<17} media de nodos expandidos: {media:6.2f} "
                     f"(reducción respecto a h = 0: {100 * (1 - media / base):5.1f} %)")

    # ---------------- 4) Ejemplos ----------------
    escribir("\n=== 4) EJEMPLOS DE RUTAS (salida 08:00 salvo que se indique) ===")
    ejemplos = [
        ("Talleres", "Hospital Metropolitano", {}),
        ("Sendero", "Exposición", {}),
        ("Hospital", "Santa Lucía", {}),
        ("Regina", "Los Ángeles", {}),
        ("Regina", "Los Ángeles", {"hora_salida": motor.hora_a_minutos("12:00")}),
        ("Mitras", "Padre Mier", {"movilidad_reducida": True}),
        ("Del Golfo", "General I. Zaragoza", {}),
        ("Del Golfo", "General I. Zaragoza", {"hora_salida": motor.hora_a_minutos("12:00")}),
        ("Sendero", "Exposición", {"cerradas": {"Cuauhtémoc"}}),
        ("Alfonso Reyes", "Regina", {"cerradas": {"Cuauhtémoc"}}),
    ]
    for o, d, cambios in ejemplos:
        opciones = motor.opciones_por_defecto()
        opciones.update(cambios)
        r = motor.a_estrella(red, o, d, opciones)
        desc = motor.describir_trayecto(red, r, opciones)
        extra = f"  {cambios}" if cambios else ""
        escribir(f"\n{o} -> {d}{extra}")
        for p in desc["pasos"]:
            escribir(f"   - {p['texto']} [{p['minutos']:.1f} min]")
        escribir(f"   Total: {r['minutos']:.1f} min | transbordos: {desc['transbordos']} | "
                 f"paradas: {desc['paradas']} | {desc['km']:.2f} km en línea recta | "
                 f"nodos expandidos: {r['expandidos']}")

    # ---------------- 5) ¿Cambian las rutas según las opciones? ----------------
    escribir("\n=== 5) PAREJAS EN LAS QUE CAMBIA LA RUTA ELEGIDA RESPECTO A LA SALIDA DE LAS 08:00 ===")
    base = motor.opciones_por_defecto()
    variantes = [
        ("salida 12:00", {"hora_salida": motor.hora_a_minutos("12:00")}),
        ("movilidad reducida", {"movilidad_reducida": True}),
        ("Cuauhtémoc cerrada", {"cerradas": {"Cuauhtémoc"}}),
    ]
    for nombre, cambios in variantes:
        opciones = dict(base, **cambios)
        cambia = 0
        for o, d in itertools.permutations(red.estaciones, 2):
            if o in opciones["cerradas"] or d in opciones["cerradas"]:
                continue
            if motor.a_estrella(red, o, d, base)["camino"] != motor.a_estrella(red, o, d, opciones)["camino"]:
                cambia += 1
        escribir(f"[{nombre}] parejas con ruta distinta: {cambia}")

    escribir("\nRESULTADO GLOBAL: " + ("TODAS LAS PRUEBAS CORRECTAS" if total_ok and fallos == 0
                                       else "HAY FALLOS"))
    with open(SALIDA, "w", encoding="utf-8") as f:
        f.write("\n".join(lineas_salida) + "\n")
    return 0 if (total_ok and fallos == 0) else 1


if __name__ == "__main__":
    sys.exit(main())
