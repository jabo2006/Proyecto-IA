# -*- coding: utf-8 -*-
"""
interfaz.py
-----------
Interfaz gráfica de escritorio (tkinter + matplotlib) para calcular el mejor
trayecto entre dos estaciones de las líneas 1, 2 y 3 de Metrorrey con A*.

Partes de la ventana:
  * Panel izquierdo: origen, destino, hora de salida, movilidad reducida y
    estaciones cerradas.
  * Centro: mapa de la red dibujado con networkx sobre las coordenadas reales
    de las estaciones. Se puede ampliar y mover con la barra de herramientas.
    Clic izquierdo en una estación = origen, clic derecho = destino. Al pasar
    el ratón, la barra de abajo dice cuál es la estación más cercana.
  * Derecha: resumen del viaje (tiempo, llegada, transbordos y paradas) y el
    itinerario parada a parada. El cálculo se hace con A* por dentro (motor.py).
"""

import ctypes
import datetime
import sys
import tkinter as tk
import unicodedata
from tkinter import messagebox, ttk

import matplotlib
matplotlib.use("TkAgg")   # matplotlib dibujará dentro de una ventana de tkinter
from matplotlib.backends.backend_tkagg import FigureCanvasTkAgg, NavigationToolbar2Tk
from matplotlib.figure import Figure
import networkx as nx

import motor

# ---------------------------------------------------------------------------
# Colores y tipografía (inspirados en la imagen de Metrorrey)
# ---------------------------------------------------------------------------
AZUL = "#0B2D6B"         # azul marino de la cabecera
ROJO = "#D7192D"
FONDO = "#F4F1EA"        # beige claro, parecido al fondo del plano oficial
BLANCO = "#FFFFFF"
GRIS = "#6B7280"
FUENTE = "Segoe UI"

# Dónde colocar el nombre de cada estación en el mapa para que no se pisen:
# (desplazamiento x, desplazamiento y en puntos, alineación horizontal, rotación)
ETIQUETA_IZQ = (-10, 0, "right", 0)
ETIQUETA_DER = (10, 0, "left", 0)
ETIQUETA_INCLINADA = (4, -7, "left", -40)
L1_TRAMO_VERTICAL = {"Talleres", "San Bernabé", "Unidad Modelo", "Aztlán", "Penitenciaría",
                     "Alfonso Reyes", "Mitras", "Simón Bolívar", "Hospital"}
ETIQUETAS_ESPECIALES = {
    "Cuauhtémoc": (-6, 10, "right", 0),
    "Félix U. Gómez": (8, 9, "left", 0),
    "General I. Zaragoza": (10, -6, "left", 0),
    "Del Golfo": (0, 10, "center", 0),
    "Colonia Obrera": (-10, 0, "right", 0),
    "Edison": (-4, -7, "right", 40),
    "Central": (-4, -7, "right", 40),
}


def posicion_etiqueta(estacion, lineas):
    """Elige dónde poner el nombre de una estación según la línea en la que está."""
    if estacion in ETIQUETAS_ESPECIALES:
        return ETIQUETAS_ESPECIALES[estacion]
    if lineas == [3]:
        return ETIQUETA_DER
    if lineas == [2]:
        return ETIQUETA_IZQ
    # Línea 1: la parte vertical (de Talleres a Hospital) a la izquierda, el resto inclinado abajo
    return ETIQUETA_IZQ if estacion in L1_TRAMO_VERTICAL else ETIQUETA_INCLINADA


class BarraMapa(NavigationToolbar2Tk):
    """Barra de herramientas del mapa con solo los botones útiles para el usuario.

    Quitamos el botón «Subplots» (ajuste de márgenes del gráfico), que no sirve
    para nada en nuestra aplicación y solo confunde."""
    toolitems = [boton for boton in NavigationToolbar2Tk.toolitems
                 if boton[0] not in ("Save", "Subplots")]


class AppMetro(tk.Tk):
    """Ventana principal de la aplicación."""

    def __init__(self):
        super().__init__()
        self.title("Metrorrey · Planificador de trayectos")
        self.configure(bg=FONDO)
        self.geometry("1450x820")
        self.minsize(1150, 700)
        # Si no es windows el sistema operativo, lanza error pero no rompe el programa, simplemente no se maximiza
        try:
            self.state("zoomed")         # en Windows abre la ventana maximizada
        except tk.TclError:
            pass

        # Cargamos la red de metro (datos + grafo de networkx)
        self.red = motor.RedMetro()
        self.nombres = sorted(self.red.estaciones, key=sin_tildes)   # para los desplegables

        self._estilos()
        self._cabecera()
        self._barra_estado()
        cuerpo = tk.Frame(self, bg=FONDO)
        cuerpo.pack(fill="both", expand=True, padx=12, pady=(8, 4))
        self._panel_opciones(cuerpo)
        self._panel_resultados(cuerpo)     # se empaqueta a la derecha antes que el mapa
        self._panel_mapa(cuerpo)

        self.dibujar_mapa()

    # ------------------------------------------------------------------
    # Construcción de la ventana
    # ------------------------------------------------------------------
    def _estilos(self):
        """Colores y letras de los controles de ttk."""
        st = ttk.Style(self)
        st.theme_use("clam")
        st.configure(".", font=(FUENTE, 10), background=FONDO)
        st.configure("Panel.TFrame", background=BLANCO)
        st.configure("Panel.TLabel", background=BLANCO, foreground="#1F2937")
        st.configure("Titulo.TLabel", background=BLANCO, foreground=AZUL, font=(FUENTE, 11, "bold"))
        st.configure("Pequeno.TLabel", background=BLANCO, foreground=GRIS, font=(FUENTE, 9))
        st.configure("TCheckbutton", background=BLANCO)
        st.configure("Buscar.TButton", font=(FUENTE, 11, "bold"), foreground=BLANCO,
                     background=ROJO, padding=(10, 8), borderwidth=0)
        st.map("Buscar.TButton", background=[("active", "#B01424")])

    def _cabecera(self):
        """Franja roja de arriba con el título y la leyenda de colores de las líneas."""
        cab = tk.Frame(self, bg=ROJO, height=58)
        cab.pack(fill="x")
        logo = tk.Canvas(cab, width=46, height=46, bg=ROJO, highlightthickness=0)
        logo.pack(side="left", padx=(16, 8), pady=6)
        logo.create_oval(3, 3, 43, 43, fill=BLANCO, outline=BLANCO)
        logo.create_text(23, 23, text="m", fill=ROJO, font=(FUENTE, 20, "bold"))
        tk.Label(cab, text="Metrorrey · Planificador de trayectos", bg=ROJO, fg=BLANCO,
                 font=(FUENTE, 17, "bold")).pack(side="left")
        tk.Label(cab, text="   Líneas 1, 2 y 3", bg=ROJO, fg="#C7D2FE",
                 font=(FUENTE, 11)).pack(side="left", pady=(6, 0))
        # Leyenda de colores de las líneas
        for n in (3, 2, 1):
            f = tk.Frame(cab, bg=ROJO)
            f.pack(side="right", padx=8)
            tk.Frame(f, bg=motor.COLORES_LINEA[n], width=26, height=6).pack(side="left", padx=4)
            tk.Label(f, text=f"Línea {n}", bg=ROJO, fg=BLANCO, font=(FUENTE, 10)).pack(side="left")

    # Aquí solo crea los 3 recuadros en blanco esos de la izquierda, luego en otros métodos escribe lo de "¿Desde donde y hasta donde?" 
    # "Hora de salida y preferencias" y "Estaciones cerradas" en el método de abajo
    def _tarjeta(self, padre, titulo):
        """Recuadro blanco con un título, para agrupar controles."""
        marco = ttk.Frame(padre, style="Panel.TFrame", padding=(12, 6))
        marco.pack(fill="x", pady=(0, 6))
        ttk.Label(marco, text=titulo, style="Titulo.TLabel").pack(anchor="w", pady=(0, 4))
        return marco

    def _panel_opciones(self, padre):
        """Panel izquierdo: lo que elige el usuario antes de calcular."""
        panel = tk.Frame(padre, bg=FONDO, width=300)
        panel.pack(side="left", fill="y", padx=(0, 10))
        panel.pack_propagate(False)

        # --- Origen y destino ---
        t = self._tarjeta(panel, "¿Desde dónde y hasta dónde?")
        ttk.Label(t, text="Origen", style="Panel.TLabel").pack(anchor="w")
        self.var_origen = tk.StringVar(value="Talleres")
        self.cb_origen = ttk.Combobox(t, textvariable=self.var_origen, values=self.nombres,
                                      state="readonly", height=20)
        self.cb_origen.pack(fill="x", pady=(0, 4))
        ttk.Label(t, text="Destino", style="Panel.TLabel").pack(anchor="w")
        self.var_destino = tk.StringVar(value="Hospital Metropolitano")
        self.cb_destino = ttk.Combobox(t, textvariable=self.var_destino, values=self.nombres,
                                       state="readonly", height=20)
        self.cb_destino.pack(fill="x")
        ttk.Button(t, text="⇅  Intercambiar", command=self.intercambiar).pack(anchor="e", pady=(6, 0))
        ttk.Label(t, text="También puedes hacer clic en el mapa:\nizquierdo = origen · derecho = destino",
                  style="Pequeno.TLabel").pack(anchor="w", pady=(4, 0))

        # --- Hora de salida ---
        t = self._tarjeta(panel, "Hora de salida y preferencias")
        fila = tk.Frame(t, bg=BLANCO)
        fila.pack(anchor="w")
        self.var_hora = tk.StringVar(value="08")
        self.var_min = tk.StringVar(value="00")
        ttk.Spinbox(fila, from_=0, to=23, width=4, textvariable=self.var_hora, format="%02.0f",
                    wrap=True).pack(side="left")
        ttk.Label(fila, text=" : ", style="Panel.TLabel").pack(side="left")
        ttk.Spinbox(fila, from_=0, to=55, increment=5, width=4, textvariable=self.var_min,
                    format="%02.0f", wrap=True).pack(side="left")
        ttk.Button(fila, text="Ahora", command=self.poner_hora_actual).pack(side="left", padx=(10, 0))

        # --- Preferencias (en la misma tarjeta que la hora) ---
        self.var_movilidad = tk.BooleanVar(value=False)
        ttk.Checkbutton(t, text="Movilidad reducida",
                        variable=self.var_movilidad).pack(anchor="w", pady=(8, 0))

        # --- Estaciones cerradas ---
        t = self._tarjeta(panel, "Estaciones cerradas")
        ttk.Label(t, text="El tren pasa sin parar: no se puede\nsubir, bajar ni transbordar. (Ctrl+clic)",
                  style="Pequeno.TLabel").pack(anchor="w")
        marco_lista = tk.Frame(t, bg=BLANCO)
        marco_lista.pack(fill="x", pady=(4, 0))
        self.lista_cerradas = tk.Listbox(marco_lista, selectmode="extended", height=9,
                                         exportselection=False, font=(FUENTE, 9),
                                         activestyle="none", selectbackground=ROJO)
        barra = ttk.Scrollbar(marco_lista, command=self.lista_cerradas.yview)
        self.lista_cerradas.config(yscrollcommand=barra.set)
        for n in self.nombres:
            self.lista_cerradas.insert("end", n)
        self.lista_cerradas.pack(side="left", fill="x", expand=True)
        barra.pack(side="left", fill="y")

        ttk.Button(panel, text="Calcular trayecto", style="Buscar.TButton",
                   command=self.calcular).pack(fill="x", pady=(2, 0))

    # Solo crea e lienzo vacío para meter el mapa luego
    def _panel_mapa(self, padre):
        """Zona central: el mapa (una figura de matplotlib) y su barra de zoom."""
        marco = tk.Frame(padre, bg=BLANCO)
        marco.pack(side="left", fill="both", expand=True)
        self.figura = Figure(figsize=(7, 6), dpi=100, facecolor=FONDO)
        self.ax = self.figura.add_axes([0, 0, 1, 1])
        self.canvas = FigureCanvasTkAgg(self.figura, master=marco)
        barra = BarraMapa(self.canvas, marco, pack_toolbar=False)   # zoom y desplazamiento
        barra.update()
        barra.pack(side="bottom", fill="x")
        self.canvas.get_tk_widget().pack(fill="both", expand=True)
        self.canvas.mpl_connect("button_press_event", self.clic_en_mapa)

    # Igual, solo el recuadro vacío de lo de la derecha
    def _panel_resultados(self, padre):
        """Panel derecho: tarjetas de resumen e itinerario."""
        panel = tk.Frame(padre, bg=FONDO, width=460)
        panel.pack(side="right", fill="y", padx=(10, 0))
        panel.pack_propagate(False)

        # Tarjetas de resumen
        resumen = tk.Frame(panel, bg=FONDO)
        resumen.pack(fill="x", pady=(0, 8))
        self.tarjetas = {}
        for i, (clave, titulo) in enumerate([("tiempo", "Tiempo total"), ("llegada", "Llegada aprox."),
                                             ("transbordos", "Transbordos"), ("paradas", "Paradas")]):
            c = tk.Frame(resumen, bg=BLANCO, padx=10, pady=6)
            c.grid(row=i // 2, column=i % 2, sticky="nsew", padx=3, pady=3)
            tk.Label(c, text=titulo, bg=BLANCO, fg=GRIS, font=(FUENTE, 9)).pack(anchor="w")
            lbl = tk.Label(c, text="—", bg=BLANCO, fg=AZUL, font=(FUENTE, 16, "bold"))
            lbl.pack(anchor="w")
            self.tarjetas[clave] = lbl
        resumen.columnconfigure(0, weight=1)
        resumen.columnconfigure(1, weight=1)

        # Itinerario (recuadro blanco con el paso a paso del viaje)
        marco = tk.Frame(panel, bg=BLANCO)
        marco.pack(fill="both", expand=True)
        tk.Label(marco, text="Itinerario", bg=BLANCO, fg=AZUL, font=(FUENTE, 11, "bold"),
                 anchor="w", padx=12, pady=6).pack(fill="x")
        self.txt_itinerario = tk.Text(marco, wrap="word", bd=0, padx=12, pady=4, font=(FUENTE, 10),
                                      bg=BLANCO, cursor="arrow")
        barra_it = ttk.Scrollbar(marco, command=self.txt_itinerario.yview)
        self.txt_itinerario.config(yscrollcommand=barra_it.set)
        barra_it.pack(side="right", fill="y")
        self.txt_itinerario.pack(fill="both", expand=True)
        it = self.txt_itinerario
        # Columnas: símbolo de la línea | hora | estación
        it.configure(tabs=("0.9c", "2.5c"))
        it.tag_configure("titulo", font=(FUENTE, 11, "bold"), foreground=AZUL, spacing1=6, spacing3=2)
        it.tag_configure("aviso", foreground=ROJO, font=(FUENTE, 9, "bold"))
        it.tag_configure("pequeno", foreground=GRIS, font=(FUENTE, 9))
        it.tag_configure("fuerte", font=(FUENTE, 10, "bold"), foreground="#1F2937")
        it.tag_configure("normal", font=(FUENTE, 10), foreground="#374151")
        it.tag_configure("hora", font=(FUENTE, 10), foreground=GRIS)
        it.tag_configure("cerrada", font=(FUENTE, 9, "italic"), foreground=ROJO)
        it.tag_configure("accion", font=(FUENTE, 9), foreground=GRIS)
        for n, color in motor.COLORES_LINEA.items():
            it.tag_configure(f"L{n}", foreground=color, font=(FUENTE, 13, "bold"))
            it.tag_configure(f"P{n}", foreground=color, font=("Segoe UI Symbol", 15))
            it.tag_configure(f"cab{n}", foreground=color, font=(FUENTE, 10, "bold"), spacing1=10,
                             spacing3=4)
        self._texto_itinerario([("Elige origen y destino y pulsa «Calcular trayecto».", "pequeno")])

    def _barra_estado(self):
        """Franja azul de abajo con mensajes cortos para el usuario."""
        self.var_estado = tk.StringVar(value="Elige origen y destino y pulsa «Calcular trayecto».")
        tk.Label(self, textvariable=self.var_estado, bg=AZUL, fg=BLANCO, anchor="w",
                 font=(FUENTE, 9), padx=12).pack(fill="x", side="bottom")

    # ------------------------------------------------------------------
    # Acciones de los botones
    # ------------------------------------------------------------------
    def intercambiar(self):
        """Botón «Intercambiar»: el origen pasa a ser el destino y al revés."""
        o, d = self.var_origen.get(), self.var_destino.get()
        self.var_origen.set(d)
        self.var_destino.set(o)

    def poner_hora_actual(self):
        """Botón «Ahora»: pone la hora del ordenador como hora de salida."""
        ahora = datetime.datetime.now() # Esto conviene explicar que es una libreria que hemos usado de python
        self.var_hora.set(f"{ahora.hour:02d}")
        self.var_min.set(f"{ahora.minute:02d}")

    def leer_opciones(self):
        """Recoge lo que ha puesto el usuario en el panel izquierdo."""
        try:
            hora = int(float(self.var_hora.get()))
            minuto = int(float(self.var_min.get()))
            if not (0 <= hora <= 23 and 0 <= minuto <= 59):
                raise ValueError
        except ValueError:
            raise ValueError("La hora de salida no es válida (formato HH:MM).")
        opciones = motor.opciones_por_defecto()
        opciones.update({
            "hora_salida": hora * 60 + minuto,
            "movilidad_reducida": self.var_movilidad.get(),
            "cerradas": {self.lista_cerradas.get(i) for i in self.lista_cerradas.curselection()},
        })
        return opciones

    def calcular(self):
        """Botón «Calcular trayecto»: lanza el A* y enseña el resultado (o un aviso si algo falla)."""
        origen, destino = self.var_origen.get(), self.var_destino.get()
        try:
            opciones = self.leer_opciones()
            if origen == destino:
                raise ValueError("El origen y el destino son la misma estación.")
            resultado = motor.a_estrella(self.red, origen, destino, opciones) # Aquí está toda la lógica del programa
        except ValueError as e:
            messagebox.showwarning("Revisa los datos", str(e))
            return

        # Esto no debería pasar, pero por seguridad
        if not resultado["encontrado"]:
            messagebox.showinfo("Sin trayecto", "No existe ningún trayecto con las estaciones cerradas indicadas.")
            return

        descripcion = motor.describir_trayecto(self.red, resultado, opciones)
        self.mostrar_itinerario(origen, destino, resultado, descripcion, opciones)
        self.dibujar_mapa(resultado["camino"], opciones["cerradas"])
        self.var_estado.set(f"Trayecto calculado: {origen} → {destino}")

    # ------------------------------------------------------------------
    # Mostrar resultados
    # ------------------------------------------------------------------
    def _texto_itinerario(self, trozos):
        """Escribe en el recuadro del itinerario una lista de (texto, estilo)."""
        self.txt_itinerario.config(state="normal")
        self.txt_itinerario.delete("1.0", "end")
        for texto, tag in trozos:
            self.txt_itinerario.insert("end", texto, tag)
        self.txt_itinerario.config(state="disabled")

    def mostrar_itinerario(self, origen, destino, resultado, desc, opciones):
        """Escribe el itinerario parada a parada, como el dibujo de una línea de metro."""
        salida = opciones["hora_salida"]
        llegada = salida + resultado["minutos"]
        self.tarjetas["tiempo"].config(text=f"{formato_min(resultado['minutos'])} min")
        self.tarjetas["llegada"].config(text=motor.minutos_a_hora(llegada))
        self.tarjetas["transbordos"].config(text=str(desc["transbordos"]))
        self.tarjetas["paradas"].config(text=str(desc["paradas"]))   # paradas recorridas

        def hora(minutos_desde_salida):
            return motor.minutos_a_hora(salida + minutos_desde_salida)

        trozos = [(f"{origen}  →  {destino}\n", "titulo"),
                  (f"Salida {hora(0)} · llegada aprox. {hora(resultado['minutos'])} · "
                   f"{formato_min(resultado['minutos'])} min\n", "pequeno")]
        if not self.red.hay_servicio(salida):
            trozos.append(("\n⚠ Según la tabla de horarios no hay servicio a esa hora (05:00–23:55). "
                           "El cálculo usa la frecuencia más baja como aproximación.\n", "aviso"))

        for paso in desc["pasos"]:
            if paso["tipo"] == "espera":
                trozos += [("\n⏱\t", "titulo"), (hora(0) + "\t", "hora"),
                           (f"Espera en el andén de la Línea {paso['linea']}\n", "normal"),
                           (f"\t\t{formato_min(paso['minutos'])} min de espera media\n", "accion")]

            elif paso["tipo"] == "viaje":
                n = paso["linea"]
                paradas = len(paso["estaciones"]) - 1
                trozos.append((f"Línea {n} → {paso['direccion']} · {paradas} "
                               f"{'parada' if paradas == 1 else 'paradas'} · "
                               f"{formato_min(paso['minutos'])} min\n", f"cab{n}"))
                ultima = len(paso["estaciones"]) - 1
                for i, (estacion, minuto) in enumerate(zip(paso["estaciones"], paso["horas"])):
                    extremo = i in (0, ultima)
                    # ● donde se sube o se baja; ┃ en las paradas por las que solo se pasa
                    trozos.append(("●\t", f"P{n}") if extremo else ("┃\t", f"L{n}"))
                    trozos.append((hora(minuto) + "\t", "hora"))
                    trozos.append((estacion, "fuerte" if extremo else "normal"))
                    if i == 0:
                        trozos.append(("  · subir", "accion"))
                    elif i == ultima:
                        es_destino = estacion == destino
                        trozos.append(("  · llegada" if es_destino else "  · bajar", "accion"))
                    elif estacion in opciones["cerradas"]:
                        trozos.append(("  · cerrada, el tren no para", "cerrada"))
                    trozos.append(("\n", "normal"))

            else:  # transbordo
                trozos += [("\n⇄\t", "titulo"),
                           (f"Transbordo en {paso['estacion']} a la Línea {paso['linea']} · "
                            f"{formato_min(paso['minutos'])} min\n", "fuerte"),
                           (f"\t\t{formato_min(paso['andar'])} min andando + "
                            f"{formato_min(paso['esperar'])} min de espera media\n", "accion")]

        if opciones["cerradas"]:
            trozos.append(("\nEstaciones cerradas: " + ", ".join(sorted(opciones["cerradas"])) + "\n",
                           "aviso"))
        trozos.append(("\nHoras aproximadas: tiempos de tren según los horarios publicados; las "
                       "esperas y los transbordos son estimaciones medias.", "pequeno"))
        self._texto_itinerario(trozos)

    # ------------------------------------------------------------------
    # Mapa
    # ------------------------------------------------------------------
    def posiciones(self):
        """Posición (x, y) de cada nodo: longitud y latitud de su estación."""
        return {n: (d["lon"], d["lat"]) for n, d in self.red.grafo.nodes(data=True)}

    def dibujar_mapa(self, camino=None, cerradas=frozenset()):
        """Dibuja la red con networkx y, si hay un camino calculado, lo resalta encima."""
        ax = self.ax
        ax.clear()
        ax.set_facecolor(FONDO)
        ax.set_axis_off()
        pos = self.posiciones()
        G = self.red.grafo

        # 1) Las líneas, cada una con su color
        for linea, color in motor.COLORES_LINEA.items():
            aristas = [(u, v) for u, v, d in G.edges(data=True)
                       if d["tipo"] == "viaje" and d["linea"] == linea]
            nx.draw_networkx_edges(G, pos, edgelist=aristas, edge_color=color, width=6,
                                   arrows=False, ax=ax, alpha=0.35 if camino else 1.0)

        # 2) El camino encontrado, más grueso y encima
        if camino:
            for u, v in zip(camino, camino[1:]):
                d = G.edges[u, v]
                if d["tipo"] == "viaje":
                    nx.draw_networkx_edges(G, pos, edgelist=[(u, v)], width=9, arrows=False, ax=ax,
                                           edge_color=motor.COLORES_LINEA[d["linea"]])

        # 3) Las estaciones
        en_camino = {G.nodes[n]["estacion"] for n in (camino or [])}
        for estacion, info in self.red.estaciones.items():
            x, y = info["lon"], info["lat"]
            transbordo = len(info["lineas"]) > 1
            borde = AZUL if transbordo else "#333333"
            relleno = BLANCO
            if estacion in cerradas:
                relleno, borde = "#9CA3AF", "#4B5563"
            ax.scatter([x], [y], s=140 if transbordo else 55, c=relleno, edgecolors=borde,
                       linewidths=2.5 if transbordo else 1.4, zorder=5)
            if estacion in cerradas:
                ax.text(x, y, "✕", ha="center", va="center", fontsize=8, color=ROJO, zorder=6,
                        fontweight="bold")
            dx, dy, ha, rot = posicion_etiqueta(estacion, info["lineas"])
            negrita = "bold" if (estacion in en_camino or transbordo) else "normal"
            ax.annotate(estacion, (x, y), xytext=(dx, dy), textcoords="offset points", ha=ha,
                        va="center" if rot == 0 else "top", rotation_mode="anchor", rotation=rot, fontsize=7.5,
                        fontweight=negrita, color=AZUL if estacion in en_camino else "#374151",
                        zorder=7, fontfamily=FUENTE)

        # 4) Marcas de origen y destino
        for estacion, color, texto in ((self.var_origen.get(), "#16A34A", "A"),
                                       (self.var_destino.get(), ROJO, "B")):
            if estacion in self.red.estaciones and camino:
                info = self.red.estaciones[estacion]
                ax.scatter([info["lon"]], [info["lat"]], s=330, c=color, edgecolors=BLANCO,
                           linewidths=2, zorder=8)
                ax.text(info["lon"], info["lat"], texto, ha="center", va="center", color=BLANCO,
                        fontsize=8, fontweight="bold", zorder=9)

        # Misma escala en x e y (corrigiendo por la latitud) para que el mapa no se deforme
        ax.set_aspect(1 / 0.9013)          # 1 / cos(25.7º)
        ax.margins(0.08)
        ax.text(0.01, 0.01, "Posiciones = coordenadas reales (datos abiertos STC Metrorrey)",
                transform=ax.transAxes, fontsize=7, color=GRIS)
        # En la barra de abajo, en lugar de las coordenadas, mostramos la estación más cercana al ratón
        ax.format_coord = self.texto_bajo_raton
        self.canvas.draw_idle()

    def estacion_cercana(self, x, y, radio=0.006):
        """Estación más cercana al punto (x = longitud, y = latitud), o None si está lejos de todas."""
        mas_cercana = min(self.red.estaciones, key=lambda e: (
            (self.red.estaciones[e]["lon"] - x) ** 2 + (self.red.estaciones[e]["lat"] - y) ** 2))
        info = self.red.estaciones[mas_cercana]
        if ((info["lon"] - x) ** 2 + (info["lat"] - y) ** 2) ** 0.5 > radio:
            return None
        return mas_cercana

    def texto_bajo_raton(self, x, y):
        """Texto que aparece en la barra del mapa al mover el ratón."""
        estacion = self.estacion_cercana(x, y)
        if estacion is None:
            return ""
        lineas = self.red.estaciones[estacion]["lineas"]
        if len(lineas) == 1:
            texto_lineas = f"Línea {lineas[0]}"
        else:
            texto_lineas = "Líneas " + " y ".join(str(n) for n in lineas) + " (transbordo)"
        return f"{estacion} · {texto_lineas}"

    # Esto conviene explicarlo en la memoria
    def clic_en_mapa(self, evento):
        """Clic izquierdo pone el origen y clic derecho el destino (la estación más cercana)."""
        if evento.inaxes != self.ax or evento.xdata is None:
            return
        if self.canvas.toolbar is not None and self.canvas.toolbar.mode:
            return                          # si está activado el zoom no hacemos nada
        mas_cercana = self.estacion_cercana(evento.xdata, evento.ydata)
        if mas_cercana is None:
            return                          # el clic está lejos de cualquier estación
        if evento.button == 1:
            self.var_origen.set(mas_cercana)
        elif evento.button == 3:
            self.var_destino.set(mas_cercana)
        self.var_estado.set(f"Origen: {self.var_origen.get()}   ·   Destino: {self.var_destino.get()}")


def formato_min(minutos):
    """59.5 -> '59,5' y 60.0 -> '60' (con coma decimal, como se escribe en español)."""
    if abs(minutos - round(minutos)) < 1e-9:
        return str(int(round(minutos)))
    return f"{minutos:.1f}".replace(".", ",")


def sin_tildes(texto):
    """Para ordenar alfabéticamente sin que las tildes molesten (Á se ordena como A)."""
    return "".join(c for c in unicodedata.normalize("NFKD", texto) if not unicodedata.combining(c))


# Esto también puede ser interesante de meter en uso de IA
def activar_alta_resolucion():
    """En Windows, evita que la ventana se vea borrosa con el escalado de pantalla."""
    if sys.platform.startswith("win"):
        try:
            ctypes.windll.shcore.SetProcessDpiAwareness(1)
        except Exception:
            pass
