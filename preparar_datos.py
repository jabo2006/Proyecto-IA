# -*- coding: utf-8 -*-
"""
preparar_datos.py
-----------------
Script de preparación de datos (se ejecuta una sola vez, antes de la app).

Lee los ficheros ORIGINALES de datos abiertos del STC Metrorrey que están en la
carpeta del proyecto (sin modificarlos) y genera un CSV pequeño y limpio con
las 38 estaciones de las líneas 1, 2 y 3 y sus coordenadas:

    datos/estaciones.csv

Los ficheros originales se descargaron del catálogo de datos abiertos del
Gobierno de Nuevo León:
    https://catalogodatos.nl.gob.mx/dataset/paradas-y-recorridos-2025-2026-stcmetrorrey
    https://catalogodatos.nl.gob.mx/dataset/paradas-oficiales-stc-metrorrey

Además comprueba que las coordenadas de cada estación son las mismas en los
cuatro trimestres publicados (4T2025, 1T2026, 2T2026 y 3T2026), para estar
seguros de que no hay datos contradictorios.

Uso:
    python preparar_datos.py
"""

import csv
import os
import unicodedata

# Carpeta donde están los CSV originales (la carpeta padre de metro_app)
CARPETA_ORIGINALES = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
CARPETA_DATOS = os.path.join(os.path.dirname(os.path.abspath(__file__)), "datos")

# Ficheros originales de paradas (todos traen las estaciones de metro al principio)
FICHEROS_PARADAS = [
    "paradas_stcm_4t2025_atributos.csv",
    "paradas_stcm_1t2026_atributos.csv",
    "paradas_stcm_2t2026_atributos.csv",
    "paradas_stcm_3t2026_atributos.csv",
]

# Fichero que usamos como referencia principal (el más reciente)
FICHERO_REFERENCIA = "paradas_stcm_3t2026_atributos.csv"

# Nombres "bonitos" (con tildes) de las estaciones, en el orden de cada línea.
# El orden sale de los horarios por línea y del plano del enunciado.
LINEA_1 = ["Talleres", "San Bernabé", "Unidad Modelo", "Aztlán", "Penitenciaría",
           "Alfonso Reyes", "Mitras", "Simón Bolívar", "Hospital", "Edison",
           "Central", "Cuauhtémoc", "Del Golfo", "Félix U. Gómez",
           "Parque Fundidora", "Y Griega", "Eloy Cavazos", "Lerdo de Tejada",
           "Exposición"]
LINEA_2 = ["Sendero", "Santiago Tapia", "San Nicolás", "Anáhuac", "Universidad",
           "Niños Héroes", "Regina", "General Anaya", "Cuauhtémoc", "Alameda",
           "Fundadores", "Padre Mier", "General I. Zaragoza"]
LINEA_3 = ["General I. Zaragoza", "Santa Lucía", "Colonia Obrera", "Félix U. Gómez",
           "Metalúrgicos", "Colonia Moderna", "Ruiz Cortines", "Los Ángeles",
           "Hospital Metropolitano"]

# Estaciones subterráneas según la leyenda del plano oficial del enunciado
SUBTERRANEAS = ["Regina", "General Anaya", "Cuauhtémoc", "Alameda", "Fundadores",
                "Padre Mier", "General I. Zaragoza"]

# En el CSV algunas estaciones se llaman un poco distinto: aquí lo arreglamos
ALIAS = {
    "moderna": "Colonia Moderna",
}


def normalizar(texto):
    """Quita tildes, espacios sobrantes y pasa a minúsculas para poder comparar nombres."""
    # El fichero de 4T2025 guarda la "ñ" con otra codificación (byte 0xA4 de la página
    # de códigos 850), que al leerlo en latin-1 aparece como "¤". Lo corregimos aquí.
    texto = texto.replace("¤", "ñ")
    texto = unicodedata.normalize("NFKD", texto)
    texto = "".join(c for c in texto if not unicodedata.combining(c))
    return " ".join(texto.lower().split())


def leer_coordenadas(nombre_fichero):
    """Devuelve {nombre_bonito: (latitud, longitud, municipio)} con las estaciones de metro de un fichero."""
    todas = set(LINEA_1 + LINEA_2 + LINEA_3)
    por_normalizado = {normalizar(n): n for n in todas}
    for alias, bonito in ALIAS.items():
        por_normalizado[alias] = bonito

    resultado = {}
    ruta = os.path.join(CARPETA_ORIGINALES, nombre_fichero)
    # Los ficheros vienen en latin-1 (no en UTF-8)
    with open(ruta, encoding="latin-1", newline="") as f:
        for fila in csv.DictReader(f):
            clave = normalizar(fila["ID_parada"])
            if clave in por_normalizado and fila["Latitud"] not in ("", "sin dato"):
                bonito = por_normalizado[clave]
                # Nos quedamos con la primera aparición (el fichero repite cada mes)
                if bonito not in resultado:
                    resultado[bonito] = (float(fila["Latitud"]), float(fila["Longitud"]),
                                         fila["Municipio"])
    return resultado


def main():
    """Comprueba los cuatro trimestres y escribe datos/estaciones.csv."""
    os.makedirs(CARPETA_DATOS, exist_ok=True)

    # 1) Leemos todos los trimestres para comprobar que coinciden
    por_fichero = {fichero: leer_coordenadas(fichero) for fichero in FICHEROS_PARADAS}
    referencia = por_fichero[FICHERO_REFERENCIA]

    todas = list(dict.fromkeys(LINEA_1 + LINEA_2 + LINEA_3))  # sin repetir y en orden
    faltan = [e for e in todas if e not in referencia]
    if faltan:
        raise SystemExit(f"No se han encontrado coordenadas para: {faltan}")

    diferencias = 0
    for fichero, datos in por_fichero.items():
        for estacion in todas:
            if estacion not in datos:
                diferencias += 1
                print(f"  Ojo: {estacion} no aparece en {fichero}")
            elif datos[estacion][:2] != referencia[estacion][:2]:
                diferencias += 1
                print(f"  Ojo: {estacion} tiene otras coordenadas en {fichero}")
    print(f"Comprobación entre trimestres: {diferencias} diferencias encontradas.")

    # 2) Escribimos el CSV limpio
    ruta_salida = os.path.join(CARPETA_DATOS, "estaciones.csv")
    with open(ruta_salida, "w", encoding="utf-8", newline="") as f:
        escritor = csv.writer(f)
        escritor.writerow(["estacion", "latitud", "longitud", "municipio", "lineas", "subterranea"])
        for estacion in todas:
            lat, lon, municipio = referencia[estacion]
            lineas = [str(n) for n, linea in ((1, LINEA_1), (2, LINEA_2), (3, LINEA_3))
                      if estacion in linea]
            escritor.writerow([estacion, lat, lon, municipio, "-".join(lineas),
                        "si" if estacion in SUBTERRANEAS else "no"])
    print(f"Escritas {len(todas)} estaciones en {ruta_salida}")


if __name__ == "__main__":
    main()
