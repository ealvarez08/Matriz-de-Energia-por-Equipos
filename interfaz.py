"""Interfaz grafica (Tkinter) para analizar el consumo de energia por equipos.

Responsabilidades separadas:
- NucleoSubprocess (nucleo_subprocess.py): comunicacion con C++ por CSV y subprocess.
- Indexadores (indexadores.py): operaciones de indexacion sobre la matriz.
- InterfazEnergia (este archivo): eventos de usuario y presentacion de resultados.

El flujo va en un solo sentido: cada evento de la interfaz le ordena a
Indexadores la operacion y luego le entrega la seleccion al nucleo C++.
Python no calcula energias ni costos; solo los muestra.

Cada operacion de indexacion tiene un proposito practico:
- Filas y columnas -> "Equipos e intervalos": analizar equipos y horas concretos.
- Corte            -> "Muestreo periodico": revisar un tramo cada N intervalos.
- Mascara booleana -> "Alto consumo": analizar solo intervalos con potencia
                      total >= umbral en W.
"""

from __future__ import annotations

import csv
import math
import string
import tkinter as tk
from dataclasses import dataclass
from pathlib import Path
from tkinter import filedialog, messagebox, ttk

import numpy as np
from matplotlib.backends.backend_tkagg import FigureCanvasTkAgg
from matplotlib.figure import Figure

from indexadores import Indexadores
from nucleo_subprocess import ErrorNucleo, NucleoSubprocess

CARPETA_PROYECTO = Path(__file__).resolve().parent
CARPETA_SALIDAS = CARPETA_PROYECTO / "salidas"
EJECUTABLE = "matriz_potencias.exe"
CSV_EJEMPLO = CARPETA_PROYECTO / "potencias_ejemplo.csv"


@dataclass
class ResultadoAnalisis:
    """Una seleccion ya calculada por C++, lista para mostrar o comparar."""

    proposito: str
    descripcion: str
    filas: list[int]
    columnas: list[int]
    matriz: np.ndarray
    salidas: dict[str, object]


class ListaOrdenada(ttk.Frame):
    """Lista de seleccion multiple que conserva el orden en que se hace clic."""

    def __init__(
        self,
        padre: tk.Misc,
        titulo: str,
        evento_todos,
        evento_limpiar,
        alto: int = 6,
    ) -> None:
        super().__init__(padre)
        self._orden: list[int] = []
        ttk.Label(self, text=titulo, font=("TkDefaultFont", 9, "bold")).pack(anchor="w")
        marco = ttk.Frame(self)
        marco.pack(fill="both", expand=True)
        self.lista = tk.Listbox(marco, selectmode="multiple", height=alto, exportselection=False)
        barra = ttk.Scrollbar(marco, orient="vertical", command=self.lista.yview)
        self.lista.configure(yscrollcommand=barra.set)
        self.lista.pack(side="left", fill="both", expand=True)
        barra.pack(side="right", fill="y")
        self.lista.bind("<<ListboxSelect>>", self._al_cambiar)

        botones = ttk.Frame(self)
        botones.pack(fill="x", pady=(2, 0))
        ttk.Button(botones, text="Todos", width=7, command=evento_todos).pack(side="left")
        ttk.Button(botones, text="Limpiar", width=7, command=evento_limpiar).pack(side="left", padx=4)
        self.etiqueta_orden = ttk.Label(botones, text="Orden: (ninguno)", foreground="#555")
        self.etiqueta_orden.pack(side="left", padx=4)

    def cargar(self, elementos: list[str]) -> None:
        self.lista.delete(0, "end")
        for elemento in elementos:
            self.lista.insert("end", elemento)
        self.limpiar()

    def _al_cambiar(self, _evento: object = None) -> None:
        actuales = set(self.lista.curselection())
        self._orden = [i for i in self._orden if i in actuales]
        self._orden += [i for i in sorted(actuales) if i not in self._orden]
        texto = ", ".join(str(i) for i in self._orden) if self._orden else "(ninguno)"
        self.etiqueta_orden.configure(text=f"Orden: {texto}")

    def seleccionar_todos(self) -> None:
        self.lista.selection_set(0, "end")
        self._al_cambiar()

    def limpiar(self) -> None:
        self.lista.selection_clear(0, "end")
        self._orden = []
        self._al_cambiar()

    def seleccion(self) -> list[int]:
        """Indices (desde cero) en el orden en que el usuario los eligio."""
        return list(self._orden)


class InterfazEnergia(tk.Tk):
    """Ventana principal: recibe eventos y coordina Indexadores y el nucleo C++."""

    def __init__(self) -> None:
        super().__init__()
        self.title("Matriz de energia por equipos - Python + nucleo C++")
        self.geometry("1280x780")
        self.minsize(1100, 680)

        self.nucleo: NucleoSubprocess | None = None
        self.indexadores: Indexadores | None = None
        self.ruta_csv: Path | None = None
        self.delta_t_h = 1.0
        self.tarifa = 800.0
        self.nombres_equipos: list[str] = []
        self.resultado_actual: ResultadoAnalisis | None = None
        self.comparacion: dict[str, ResultadoAnalisis | None] = {"A": None, "B": None}

        CARPETA_SALIDAS.mkdir(exist_ok=True)
        self._construir()
        self._registrar("Interfaz lista. Cargue un CSV o el caso de verificacion.")

    # ------------------------------------------------------------------ UI
    def _construir(self) -> None:
        panel = ttk.PanedWindow(self, orient="horizontal")
        panel.pack(fill="both", expand=True, padx=6, pady=6)
        izquierda = ttk.Frame(panel, width=430)
        derecha = ttk.Frame(panel)
        panel.add(izquierda, weight=0)
        panel.add(derecha, weight=1)

        self._construir_datos(izquierda)
        self._construir_analisis(izquierda)
        self._construir_resultados(derecha)

        self.estado = ttk.Label(self, text="Sin datos cargados", anchor="w", relief="sunken")
        self.estado.pack(fill="x", side="bottom")

    def _construir_datos(self, padre: ttk.Frame) -> None:
        caja = ttk.LabelFrame(padre, text="1. Datos y parametros")
        caja.pack(fill="x", pady=(0, 6))

        fila = ttk.Frame(caja)
        fila.pack(fill="x", padx=6, pady=4)
        ttk.Button(fila, text="Cargar CSV...", command=self.evento_cargar_csv).pack(side="left")
        ttk.Button(fila, text="Caso de verificacion", command=self.evento_cargar_ejemplo).pack(
            side="left", padx=6
        )
        self.etiqueta_archivo = ttk.Label(fila, text="(ningun archivo)", foreground="#555")
        self.etiqueta_archivo.pack(side="left")

        fila = ttk.Frame(caja)
        fila.pack(fill="x", padx=6, pady=2)
        ttk.Label(fila, text="Δt [h]:").pack(side="left")
        self.var_delta_t = tk.StringVar(value="1")
        ttk.Entry(fila, textvariable=self.var_delta_t, width=7).pack(side="left", padx=(2, 10))
        ttk.Label(fila, text="Tarifa c [COP/kWh]:").pack(side="left")
        self.var_tarifa = tk.StringVar(value="800")
        ttk.Entry(fila, textvariable=self.var_tarifa, width=8).pack(side="left", padx=2)
        ttk.Button(fila, text="Aplicar", command=self.evento_aplicar_parametros).pack(side="left", padx=6)

        fila = ttk.Frame(caja)
        fila.pack(fill="x", padx=6, pady=(2, 6))
        ttk.Label(fila, text="Nombres de equipos (separados por coma):").pack(anchor="w")
        self.var_nombres = tk.StringVar()
        ttk.Entry(fila, textvariable=self.var_nombres).pack(side="left", fill="x", expand=True)
        ttk.Button(fila, text="Renombrar", command=self.evento_renombrar_equipos).pack(side="left", padx=4)

    def _construir_analisis(self, padre: ttk.Frame) -> None:
        caja = ttk.LabelFrame(padre, text="2. Analisis (indexadores -> nucleo C++)")
        caja.pack(fill="both", expand=True)
        pestanas = ttk.Notebook(caja)
        pestanas.pack(fill="both", expand=True, padx=4, pady=4)

        # a) Filas y columnas explicitas
        tab = ttk.Frame(pestanas)
        pestanas.add(tab, text="Equipos e intervalos")
        ttk.Label(
            tab,
            wraplength=390,
            text="Analice equipos y horas concretos. Se toman todas las combinaciones "
            "de intervalos y equipos, en el orden en que los elija.",
        ).pack(anchor="w", padx=4, pady=4)
        self.lista_intervalos = ListaOrdenada(
            tab,
            "Intervalos (indice · horario)",
            self.evento_todos_intervalos,
            self.evento_limpiar_intervalos,
        )
        self.lista_intervalos.pack(fill="both", expand=True, padx=4)
        self.lista_equipos_a = ListaOrdenada(
            tab,
            "Equipos (indice · nombre)",
            self.evento_todos_equipos,
            self.evento_limpiar_equipos,
            alto=4,
        )
        self.lista_equipos_a.pack(fill="both", expand=True, padx=4, pady=4)
        ttk.Button(tab, text="Analizar equipos e intervalos", command=self.evento_analizar_filas_columnas).pack(
            pady=4
        )

        # b) Corte
        tab = ttk.Frame(pestanas)
        pestanas.add(tab, text="Muestreo periodico")
        ttk.Label(
            tab,
            wraplength=390,
            text="Revise un tramo del periodo tomando un intervalo cada N "
            "(inicio incluido, fin excluido, paso entero positivo). "
            "Ej.: inicio 0, fin 4, paso 2 -> intervalos 0 y 2.",
        ).pack(anchor="w", padx=4, pady=4)
        self.vars_corte: dict[str, tk.StringVar] = {}
        rejilla = ttk.Frame(tab)
        rejilla.pack(padx=4, pady=4, anchor="w")
        for col, encabezado in enumerate(("", "Inicio", "Fin", "Paso")):
            ttk.Label(rejilla, text=encabezado).grid(row=0, column=col, padx=4)
        for fila, eje in enumerate(("Intervalos", "Equipos"), start=1):
            ttk.Label(rejilla, text=eje).grid(row=fila, column=0, sticky="w", padx=4)
            for col, parte in enumerate(("inicio", "fin", "paso"), start=1):
                var = tk.StringVar()
                self.vars_corte[f"{eje}_{parte}"] = var
                ttk.Entry(rejilla, textvariable=var, width=7).grid(row=fila, column=col, padx=4, pady=2)
        self.etiqueta_corte = ttk.Label(tab, text="", foreground="#555", wraplength=390)
        self.etiqueta_corte.pack(anchor="w", padx=4)
        ttk.Button(tab, text="Vista previa del tramo", command=self.evento_vista_previa_corte).pack(pady=2)
        ttk.Button(tab, text="Analizar tramo", command=self.evento_analizar_corte).pack(pady=2)

        # c) Mascara booleana
        tab = ttk.Frame(pestanas)
        pestanas.add(tab, text="Alto consumo")
        ttk.Label(
            tab,
            wraplength=390,
            text="Analice solo los intervalos de alto consumo. Orden del filtro: "
            "(1) sumar todos los equipos de cada intervalo de la matriz original, "
            "(2) conservar los intervalos con suma >= umbral, (3) elegir equipos.",
        ).pack(anchor="w", padx=4, pady=4)
        fila = ttk.Frame(tab)
        fila.pack(fill="x", padx=4)
        ttk.Label(fila, text="Umbral [W]:").pack(side="left")
        self.var_umbral = tk.StringVar(value="350")
        ttk.Entry(fila, textvariable=self.var_umbral, width=9).pack(side="left", padx=4)
        ttk.Button(fila, text="Ver intervalos que lo superan", command=self.evento_vista_previa_mascara).pack(
            side="left"
        )
        self.etiqueta_mascara = ttk.Label(tab, text="", foreground="#555", wraplength=390)
        self.etiqueta_mascara.pack(anchor="w", padx=4, pady=2)
        self.lista_equipos_c = ListaOrdenada(
            tab,
            "Equipos a incluir (indice · nombre)",
            self.evento_todos_equipos_alto_consumo,
            self.evento_limpiar_equipos_alto_consumo,
            alto=5,
        )
        self.lista_equipos_c.pack(fill="both", expand=True, padx=4)
        ttk.Button(tab, text="Analizar alto consumo", command=self.evento_analizar_mascara).pack(pady=4)

        # Acciones sobre el resultado actual
        acciones = ttk.Frame(padre)
        acciones.pack(fill="x", pady=6)
        ttk.Button(acciones, text="Guardar como A", command=lambda: self.evento_guardar_comparacion("A")).pack(
            side="left"
        )
        ttk.Button(acciones, text="Guardar como B", command=lambda: self.evento_guardar_comparacion("B")).pack(
            side="left", padx=4
        )
        ttk.Button(acciones, text="Exportar resultado...", command=self.evento_exportar_resultado).pack(
            side="right"
        )

    def _construir_resultados(self, padre: ttk.Frame) -> None:
        self.pestanas_resultado = ttk.Notebook(padre)
        self.pestanas_resultado.pack(fill="both", expand=True)

        # Resultados + grafica
        tab = ttk.Frame(self.pestanas_resultado)
        self.pestanas_resultado.add(tab, text="Resultados")
        self.etiqueta_titulo = ttk.Label(tab, text="", font=("TkDefaultFont", 11, "bold"))
        self.etiqueta_titulo.pack(anchor="w", padx=6, pady=(6, 0))
        self.etiqueta_descripcion = ttk.Label(tab, text="", foreground="#555", wraplength=780)
        self.etiqueta_descripcion.pack(anchor="w", padx=6)

        superior = ttk.Frame(tab)
        superior.pack(fill="x", padx=6, pady=6)
        caja = ttk.LabelFrame(superior, text="Matriz seleccionada [W]")
        caja.pack(side="left", fill="both", expand=True)
        self.tabla_matriz = ttk.Treeview(caja, show="headings", height=8)
        self.tabla_matriz.pack(fill="both", expand=True, padx=4, pady=4)

        caja = ttk.LabelFrame(superior, text="Salidas calculadas por C++")
        caja.pack(side="left", fill="both", padx=(6, 0))
        self.tabla_energia = ttk.Treeview(caja, columns=("equipo", "energia"), show="headings", height=6)
        self.tabla_energia.heading("equipo", text="Equipo")
        self.tabla_energia.heading("energia", text="Ej [kWh]")
        self.tabla_energia.column("equipo", width=160)
        self.tabla_energia.column("energia", width=100, anchor="e")
        self.tabla_energia.pack(fill="both", padx=4, pady=4)
        self.etiqueta_totales = ttk.Label(caja, text="", font=("TkDefaultFont", 10, "bold"), justify="left")
        self.etiqueta_totales.pack(anchor="w", padx=4, pady=4)

        caja = ttk.LabelFrame(tab, text="Potencia total por intervalo Pi [W]")
        caja.pack(fill="both", expand=True, padx=6, pady=(0, 6))
        self.figura = Figure(figsize=(7, 3), dpi=100)
        self.eje = self.figura.add_subplot(111)
        self.lienzo = FigureCanvasTkAgg(self.figura, master=caja)
        self.lienzo.get_tk_widget().pack(fill="both", expand=True)

        # Comparacion
        tab = ttk.Frame(self.pestanas_resultado)
        self.pestanas_resultado.add(tab, text="Comparacion A vs B")
        columnas = ("campo", "A", "B", "diferencia")
        self.tabla_comparacion = ttk.Treeview(tab, columns=columnas, show="headings", height=8)
        encabezados = {"campo": "", "A": "Seleccion A", "B": "Seleccion B", "diferencia": "B − A"}
        for col, ancho in zip(columnas, (170, 260, 260, 180)):
            self.tabla_comparacion.heading(col, text=encabezados[col])
            self.tabla_comparacion.column(col, width=ancho)
        self.tabla_comparacion.pack(fill="x", padx=6, pady=6)
        ttk.Button(tab, text="Exportar comparacion...", command=self.evento_exportar_comparacion).pack(
            anchor="w", padx=6, pady=6
        )

        # Indices <-> nombres
        tab = ttk.Frame(self.pestanas_resultado)
        self.pestanas_resultado.add(tab, text="Indices y nombres")
        self.tabla_indices = ttk.Treeview(tab, columns=("tipo", "indice", "nombre"), show="headings")
        for col, texto in (("tipo", "Eje"), ("indice", "Indice (desde 0)"), ("nombre", "Nombre")):
            self.tabla_indices.heading(col, text=texto)
        self.tabla_indices.pack(fill="both", expand=True, padx=6, pady=6)

        # Registro de eventos
        tab = ttk.Frame(self.pestanas_resultado)
        self.pestanas_resultado.add(tab, text="Registro de eventos")
        self.registro = tk.Text(tab, height=10, wrap="word", font=("Courier", 9))
        self.registro.pack(fill="both", expand=True, padx=6, pady=6)

    # ------------------------------------------------------------ utilidades
    def _registrar(self, texto: str) -> None:
        self.registro.insert("end", f"• {texto}\n")
        self.registro.see("end")

    def _error(self, titulo: str, error: Exception) -> None:
        self._registrar(f"ERROR ({titulo}): {error}")
        self.estado.configure(text=f"Error: {error}")
        messagebox.showerror(titulo, str(error))

    def _hay_datos(self) -> bool:
        if self.indexadores is None:
            messagebox.showwarning("Sin datos", "Primero cargue un CSV o el caso de verificacion.")
            return False
        return True

    @staticmethod
    def _leer_numero(texto: str, nombre: str) -> float:
        try:
            return float(texto.strip().replace(",", "."))
        except ValueError as error:
            raise ValueError(f"{nombre} debe ser un numero.") from error

    @staticmethod
    def _leer_entero(texto: str, nombre: str) -> int:
        try:
            valor = float(texto.strip().replace(",", "."))
        except ValueError as error:
            raise ValueError(f"{nombre} debe ser un numero entero.") from error
        if not math.isfinite(valor) or not valor.is_integer():
            raise ValueError(f"{nombre} debe ser un numero entero.")
        return int(valor)

    def _nombre_intervalo(self, i: int) -> str:
        inicio = i * self.delta_t_h
        return f"{i} · {inicio:g}–{inicio + self.delta_t_h:g} h"

    def _nombre_equipo(self, j: int) -> str:
        return self.nombres_equipos[j]

    @staticmethod
    def _nombres_por_defecto(cantidad: int) -> list[str]:
        letras = string.ascii_uppercase
        return [f"Equipo {letras[j]}" if j < len(letras) else f"Equipo {j}" for j in range(cantidad)]

    # ----------------------------------------------------- eventos: datos
    def evento_cargar_csv(self) -> None:
        """Evento del boton 'Cargar CSV...'."""
        ruta = filedialog.askopenfilename(
            title="Seleccione la matriz de potencias",
            filetypes=[("Archivos CSV", "*.csv"), ("Todos", "*.*")],
            initialdir=CARPETA_PROYECTO,
        )
        if ruta:
            self._cargar(Path(ruta), nombres=None)

    def evento_cargar_ejemplo(self) -> None:
        """Evento del boton 'Caso de verificacion': matriz del enunciado, Δt = 1 h, c = 800."""
        self.var_delta_t.set("1")
        self.var_tarifa.set("800")
        self._cargar(CSV_EJEMPLO, nombres=None)

    def evento_aplicar_parametros(self) -> None:
        """Evento 'Aplicar': C++ vuelve a procesar la matriz con el nuevo Δt y tarifa."""
        if self._hay_datos() and self.ruta_csv is not None:
            self._cargar(self.ruta_csv, nombres=self.nombres_equipos)

    def evento_renombrar_equipos(self) -> None:
        """Evento 'Renombrar': asocia nombres a los indices de las columnas."""
        if not self._hay_datos():
            return
        nombres = [n.strip() for n in self.var_nombres.get().split(",")]
        if len(nombres) != len(self.nombres_equipos) or any(not n for n in nombres):
            self._error(
                "Nombres invalidos",
                ValueError(f"Escriba exactamente {len(self.nombres_equipos)} nombres separados por coma."),
            )
            return
        self.nombres_equipos = nombres
        self._refrescar_listas()
        self._registrar(f"Evento 'Renombrar': equipos = {nombres}")

    def _cargar(self, ruta: Path, nombres: list[str] | None) -> None:
        try:
            delta_t = self._leer_numero(self.var_delta_t.get(), "Δt")
            tarifa = self._leer_numero(self.var_tarifa.get(), "La tarifa")
            # C++ valida la matriz, Δt y la tarifa antes de que Python la use.
            nucleo = NucleoSubprocess(
                ruta,
                CARPETA_SALIDAS / "resultados_original.csv",
                delta_t_h=delta_t,
                costo_unitario_cop_por_kwh=tarifa,
                ejecutable=EJECUTABLE,
            )
        except (ErrorNucleo, ValueError, IndexError, TypeError) as error:
            self._error("No se pudo cargar la matriz", error)
            return

        self.nucleo = nucleo
        self.indexadores = Indexadores(nucleo)
        self.ruta_csv = ruta
        self.delta_t_h, self.tarifa = delta_t, tarifa
        cantidad_equipos = nucleo.matriz.shape[1]
        if nombres is None or len(nombres) != cantidad_equipos:
            nombres = self._nombres_por_defecto(cantidad_equipos)
        self.nombres_equipos = list(nombres)
        self.comparacion = {"A": None, "B": None}
        self._mostrar_comparacion()

        filas, cols = nucleo.matriz.shape
        self.etiqueta_archivo.configure(text=ruta.name)
        self.estado.configure(
            text=f"{ruta.name}: {filas} intervalos × {cols} equipos · Δt = {delta_t:g} h · c = {tarifa:g} COP/kWh"
        )
        self._registrar(
            f"Evento 'Cargar': C++ ({EJECUTABLE} {ruta.name} resultados_original.csv {delta_t:g} {tarifa:g}) "
            f"validó la matriz {filas}×{cols}; salidas originales: "
            f"Ej={nucleo.salidas_originales['energia_por_equipo_kwh'].tolist()} kWh, "
            f"E={nucleo.salidas_originales['energia_total_kwh']:g} kWh, "
            f"C={nucleo.salidas_originales['costo_total_cop']:g} COP, "
            f"Pi={nucleo.salidas_originales['potencia_total_por_intervalo_w'].tolist()} W"
        )
        self._refrescar_listas()

        # Vista inicial: la matriz completa, con resultados que ya calculo C++.
        self._mostrar(
            ResultadoAnalisis(
                proposito="Matriz completa",
                descripcion="Todos los intervalos y equipos del archivo cargado.",
                filas=list(range(filas)),
                columnas=list(range(cols)),
                matriz=nucleo.matriz,
                salidas=nucleo.salidas_originales,
            )
        )

    def _refrescar_listas(self) -> None:
        assert self.nucleo is not None
        filas, cols = self.nucleo.matriz.shape
        intervalos = [self._nombre_intervalo(i) for i in range(filas)]
        equipos = [f"{j} · {self._nombre_equipo(j)}" for j in range(cols)]
        self.lista_intervalos.cargar(intervalos)
        self.lista_equipos_a.cargar(equipos)
        self.lista_equipos_c.cargar(equipos)
        self.lista_equipos_c.seleccionar_todos()
        self.var_nombres.set(", ".join(self.nombres_equipos))
        valores_corte = {
            "Intervalos_inicio": 0, "Intervalos_fin": filas, "Intervalos_paso": 1,
            "Equipos_inicio": 0, "Equipos_fin": cols, "Equipos_paso": 1,
        }
        for clave, valor in valores_corte.items():
            self.vars_corte[clave].set(str(valor))
        self.etiqueta_corte.configure(text="")
        self.etiqueta_mascara.configure(text="")

        self.tabla_indices.delete(*self.tabla_indices.get_children())
        for j in range(cols):
            self.tabla_indices.insert("", "end", values=("Equipo (columna)", j, self._nombre_equipo(j)))
        for i in range(filas):
            self.tabla_indices.insert("", "end", values=("Intervalo (fila)", i, self._nombre_intervalo(i)))

    # ------------------------------------------------ eventos de seleccion
    def evento_todos_intervalos(self) -> None:
        """Evento 'Todos' de la lista de intervalos: selecciona todas las filas."""
        self.lista_intervalos.seleccionar_todos()
        self._registrar(f"Evento 'Todos' en intervalos: {self.lista_intervalos.seleccion()}")

    def evento_limpiar_intervalos(self) -> None:
        """Evento 'Limpiar' de la lista de intervalos: quita la seleccion de filas."""
        self.lista_intervalos.limpiar()
        self._registrar("Evento 'Limpiar' en intervalos")

    def evento_todos_equipos(self) -> None:
        """Evento 'Todos' de Equipos e intervalos: selecciona todos los equipos."""
        self.lista_equipos_a.seleccionar_todos()
        self._registrar(f"Evento 'Todos' en Equipos e intervalos: {self.lista_equipos_a.seleccion()}")

    def evento_limpiar_equipos(self) -> None:
        """Evento 'Limpiar' de Equipos e intervalos: quita la seleccion de equipos."""
        self.lista_equipos_a.limpiar()
        self._registrar("Evento 'Limpiar' en Equipos e intervalos")

    def evento_todos_equipos_alto_consumo(self) -> None:
        """Evento 'Todos' de Alto consumo: incluye todos los equipos disponibles."""
        self.lista_equipos_c.seleccionar_todos()
        self._registrar(f"Evento 'Todos' en Alto consumo: {self.lista_equipos_c.seleccion()}")

    def evento_limpiar_equipos_alto_consumo(self) -> None:
        """Evento 'Limpiar' de Alto consumo: quita todos los equipos seleccionados."""
        self.lista_equipos_c.limpiar()
        self._registrar("Evento 'Limpiar' en Alto consumo")

    # ------------------------------------------------- eventos: analisis
    def evento_analizar_filas_columnas(self) -> None:
        """Evento 'Analizar equipos e intervalos' -> Indexadores.filas_y_columnas."""
        if not self._hay_datos():
            return
        assert self.indexadores is not None
        filas = self.lista_intervalos.seleccion()
        columnas = self.lista_equipos_a.seleccion()
        try:
            seleccion = self.indexadores.filas_y_columnas(filas, columnas)
        except (IndexError, TypeError, ValueError) as error:
            self._error("Seleccion invalida", error)
            return
        self._registrar(f"Evento 'Analizar equipos e intervalos': Indexadores.filas_y_columnas({filas}, {columnas})")
        self._calcular(
            "Equipos e intervalos",
            f"Intervalos {filas} × equipos {columnas} (todas las combinaciones, en el orden elegido).",
            filas, columnas, seleccion,
        )

    def _leer_corte(self) -> tuple[tuple[int, int, int], tuple[int, int, int]]:
        def tramo(eje: str) -> tuple[int, int, int]:
            return tuple(
                self._leer_entero(self.vars_corte[f"{eje}_{parte}"].get(), f"{parte.capitalize()} de {eje.lower()}")
                for parte in ("inicio", "fin", "paso")
            )  # type: ignore[return-value]

        return tramo("Intervalos"), tramo("Equipos")

    def evento_vista_previa_corte(self) -> None:
        """Evento 'Vista previa del tramo': muestra que intervalos y equipos se tomaran."""
        if not self._hay_datos():
            return
        assert self.indexadores is not None
        try:
            (fi, ff, fp), (ci, cf, cp) = self._leer_corte()
            self.indexadores.corte(fi, ff, fp, ci, cf, cp)
        except (IndexError, TypeError, ValueError) as error:
            self._error("Tramo invalido", error)
            return
        self._registrar(
            f"Evento 'Vista previa del tramo': Indexadores.corte({fi}, {ff}, {fp}, {ci}, {cf}, {cp})"
        )
        self._mostrar_vista_previa_corte(fi, ff, fp, ci, cf, cp)

    def _mostrar_vista_previa_corte(
        self, fi: int, ff: int, fp: int, ci: int, cf: int, cp: int
    ) -> None:
        """Actualiza el texto de vista previa sin volver a ejecutar la indexacion."""
        filas = list(range(fi, ff, fp)) if fp > 0 else []
        columnas = list(range(ci, cf, cp)) if cp > 0 else []
        self.etiqueta_corte.configure(
            text=f"[{fi}:{ff}:{fp}] -> intervalos {filas}\n[{ci}:{cf}:{cp}] -> equipos "
            f"{[self._nombre_equipo(j) for j in columnas if 0 <= j < len(self.nombres_equipos)]}"
        )

    def evento_analizar_corte(self) -> None:
        """Evento 'Analizar tramo' -> Indexadores.corte."""
        if not self._hay_datos():
            return
        assert self.indexadores is not None
        try:
            (fi, ff, fp), (ci, cf, cp) = self._leer_corte()
            seleccion = self.indexadores.corte(fi, ff, fp, ci, cf, cp)
        except (IndexError, TypeError, ValueError) as error:
            self._error("Tramo invalido", error)
            return
        filas, columnas = list(range(fi, ff, fp)), list(range(ci, cf, cp))
        self._mostrar_vista_previa_corte(fi, ff, fp, ci, cf, cp)
        self._registrar(f"Evento 'Analizar tramo': Indexadores.corte({fi}, {ff}, {fp}, {ci}, {cf}, {cp})")
        self._calcular(
            "Muestreo periodico",
            f"Intervalos [{fi}:{ff}:{fp}] = {filas}; equipos [{ci}:{cf}:{cp}] = {columnas}.",
            filas, columnas, seleccion,
        )

    def _leer_umbral(self) -> float:
        return self._leer_numero(self.var_umbral.get(), "El umbral")

    def evento_vista_previa_mascara(self) -> None:
        """Evento 'Ver intervalos que lo superan' -> Indexadores.mascara_filas_por_umbral."""
        if not self._hay_datos():
            return
        assert self.indexadores is not None
        try:
            umbral = self._leer_umbral()
            mascara = self.indexadores.mascara_filas_por_umbral(umbral)
        except (TypeError, ValueError) as error:
            self._error("Umbral invalido", error)
            return
        self._registrar(
            f"Evento 'Ver intervalos que lo superan': "
            f"Indexadores.mascara_filas_por_umbral({umbral:g}) -> {mascara.tolist()}"
        )
        self._mostrar_vista_previa_mascara(umbral, mascara)

    def _mostrar_vista_previa_mascara(self, umbral: float, mascara: np.ndarray) -> None:
        """Actualiza la vista de la máscara sin volver a llamar a Indexadores."""
        filas = np.flatnonzero(mascara).tolist()
        self.etiqueta_mascara.configure(
            text=f"Mascara (suma por intervalo >= {umbral:g} W): {mascara.tolist()}\n-> intervalos {filas}"
        )

    def evento_analizar_mascara(self) -> None:
        """Evento 'Analizar alto consumo' -> Indexadores.mascara_booleana."""
        if not self._hay_datos():
            return
        assert self.indexadores is not None
        columnas = self.lista_equipos_c.seleccion()
        try:
            umbral = self._leer_umbral()
            mascara = self.indexadores.mascara_filas_por_umbral(umbral)
            seleccion = self.indexadores.mascara_booleana(umbral, columnas)
        except (IndexError, TypeError, ValueError) as error:
            self._error("Seleccion invalida", error)
            return
        filas = np.flatnonzero(mascara).tolist()
        self._mostrar_vista_previa_mascara(umbral, mascara)
        self._registrar(
            f"Evento 'Analizar alto consumo': Indexadores.mascara_filas_por_umbral({umbral:g}) "
            f"-> {mascara.tolist()}"
        )
        self._registrar(f"Evento 'Analizar alto consumo': Indexadores.mascara_booleana({umbral:g}, {columnas})")
        self._calcular(
            "Alto consumo",
            f"Intervalos con potencia total >= {umbral:g} W en la matriz original: {filas}; equipos {columnas}.",
            filas, columnas, seleccion,
        )

    def _calcular(
        self, proposito: str, descripcion: str, filas: list[int], columnas: list[int], seleccion: np.ndarray
    ) -> None:
        """Envia la seleccion al nucleo C++. Una seleccion vacia la rechaza C++."""
        assert self.indexadores is not None
        entrada = CARPETA_SALIDAS / "seleccion_entrada.csv"
        salida = CARPETA_SALIDAS / "seleccion_resultados.csv"
        try:
            salidas = self.indexadores.calcular_seleccionada(seleccion, entrada, salida)
        except (ErrorNucleo, ValueError, IndexError, TypeError) as error:
            self._error("El nucleo C++ rechazo la seleccion", error)
            return
        self._registrar(
            f"  C++: {EJECUTABLE} {entrada.name} {salida.name} {self.delta_t_h:g} {self.tarifa:g} -> "
            f"Ej = {salidas['energia_por_equipo_kwh'].tolist()} kWh, "
            f"E = {salidas['energia_total_kwh']:g} kWh, C = {salidas['costo_total_cop']:g} COP, "
            f"Pi = {salidas['potencia_total_por_intervalo_w'].tolist()} W"
        )
        self._mostrar(ResultadoAnalisis(proposito, descripcion, filas, columnas, seleccion, salidas))

    # ---------------------------------------------- presentacion de resultados
    def _mostrar(self, resultado: ResultadoAnalisis) -> None:
        self.resultado_actual = resultado
        self.pestanas_resultado.select(0)
        self.etiqueta_titulo.configure(text=resultado.proposito)
        self.etiqueta_descripcion.configure(text=resultado.descripcion)

        nombres_cols = [f"{j} · {self._nombre_equipo(j)}" for j in resultado.columnas]
        columnas = ["intervalo", *[f"c{k}" for k in range(len(nombres_cols))]]
        self.tabla_matriz.delete(*self.tabla_matriz.get_children())
        self.tabla_matriz.configure(columns=columnas)
        self.tabla_matriz.heading("intervalo", text="Intervalo")
        self.tabla_matriz.column("intervalo", width=110)
        for k, nombre in enumerate(nombres_cols):
            self.tabla_matriz.heading(f"c{k}", text=nombre)
            self.tabla_matriz.column(f"c{k}", width=95, anchor="e")
        for i, fila in zip(resultado.filas, resultado.matriz):
            self.tabla_matriz.insert("", "end", values=(self._nombre_intervalo(i), *[f"{v:g}" for v in fila]))

        energias = resultado.salidas["energia_por_equipo_kwh"]
        self.tabla_energia.delete(*self.tabla_energia.get_children())
        for nombre, energia in zip(nombres_cols, energias):  # type: ignore[arg-type]
            self.tabla_energia.insert("", "end", values=(nombre, f"{energia:.4g}"))
        self.etiqueta_totales.configure(
            text=f"Energia total E = {resultado.salidas['energia_total_kwh']:.4g} kWh\n"
            f"Costo total C = {resultado.salidas['costo_total_cop']:,.2f} COP"
        )

        potencias = resultado.salidas["potencia_total_por_intervalo_w"]
        self.eje.clear()
        etiquetas = [str(i) for i in resultado.filas]
        self.eje.bar(etiquetas, potencias, color="#2f6f9f")  # type: ignore[arg-type]
        self.eje.set_xlabel("Intervalo (indice)")
        self.eje.set_ylabel("Pi [W]")
        self.eje.set_title(f"{resultado.proposito}: potencia total por intervalo", fontsize=10)
        self.eje.grid(axis="y", alpha=0.3)
        self.figura.tight_layout()
        self.lienzo.draw()
        self.estado.configure(
            text=f"{resultado.proposito}: {len(resultado.filas)} intervalos × {len(resultado.columnas)} equipos · "
            f"E = {resultado.salidas['energia_total_kwh']:g} kWh · C = {resultado.salidas['costo_total_cop']:g} COP"
        )

    # ----------------------------------------------- eventos: comparacion
    def evento_guardar_comparacion(self, clave: str) -> None:
        """Eventos 'Guardar como A' / 'Guardar como B'."""
        if self.resultado_actual is None:
            messagebox.showwarning("Sin resultado", "Primero realice un analisis.")
            return
        self.comparacion[clave] = self.resultado_actual
        self._registrar(f"Evento 'Guardar como {clave}': {self.resultado_actual.proposito}")
        self._mostrar_comparacion()
        self.pestanas_resultado.select(1)

    def _filas_comparacion(self) -> list[tuple[str, str, str]]:
        def campos(r: ResultadoAnalisis | None) -> list[str]:
            if r is None:
                return ["—"] * 6
            return [
                r.proposito,
                str(r.filas),
                ", ".join(self._nombre_equipo(j) for j in r.columnas),
                ", ".join(f"{e:.4g}" for e in r.salidas["energia_por_equipo_kwh"]),  # type: ignore[union-attr]
                f"{r.salidas['energia_total_kwh']:.4g}",
                f"{r.salidas['costo_total_cop']:.2f}",
            ]

        nombres = ["Proposito", "Intervalos", "Equipos", "Ej [kWh]", "Energia E [kWh]", "Costo C [COP]"]
        return list(zip(nombres, campos(self.comparacion["A"]), campos(self.comparacion["B"])))

    def _mostrar_comparacion(self) -> None:
        self.tabla_comparacion.delete(*self.tabla_comparacion.get_children())
        for fila in self._filas_comparacion():
            self.tabla_comparacion.insert("", "end", values=(*fila, ""))
        a, b = self.comparacion["A"], self.comparacion["B"]
        if a is not None and b is not None:
            de = b.salidas["energia_total_kwh"] - a.salidas["energia_total_kwh"]  # type: ignore[operator]
            dc = b.salidas["costo_total_cop"] - a.salidas["costo_total_cop"]  # type: ignore[operator]
            self.tabla_comparacion.insert(
                "", "end", values=("Diferencia de energía E [kWh]", "", "", f"{de:+.4g}")
            )
            self.tabla_comparacion.insert(
                "", "end", values=("Diferencia de costo C [COP]", "", "", f"{dc:+,.2f}")
            )

    # --------------------------------------------------- eventos: exportar
    def evento_exportar_resultado(self) -> None:
        """Evento 'Exportar resultado...': guarda seleccion y salidas en CSV."""
        r = self.resultado_actual
        if r is None:
            messagebox.showwarning("Sin resultado", "Primero realice un analisis.")
            return
        ruta = filedialog.asksaveasfilename(
            title="Exportar resultado", defaultextension=".csv",
            initialdir=CARPETA_SALIDAS, initialfile="resultado.csv", filetypes=[("CSV", "*.csv")],
        )
        if not ruta:
            return
        nombres = [self._nombre_equipo(j) for j in r.columnas]
        try:
            with open(ruta, "w", newline="", encoding="utf-8-sig") as archivo:
                w = csv.writer(archivo)
                w.writerow(["Proposito", r.proposito])
                w.writerow(["Descripcion", r.descripcion])
                w.writerow(["Delta t [h]", self.delta_t_h, "Tarifa [COP/kWh]", self.tarifa])
                w.writerow([])
                w.writerow(["Intervalo", *nombres, "Pi [W]"])
                for i, fila, pi in zip(r.filas, r.matriz, r.salidas["potencia_total_por_intervalo_w"]):  # type: ignore[arg-type]
                    w.writerow([i, *[f"{v:g}" for v in fila], f"{pi:g}"])
                w.writerow([])
                w.writerow(["Ej [kWh]", *[f"{e:g}" for e in r.salidas["energia_por_equipo_kwh"]]])  # type: ignore[union-attr]
                w.writerow(["E [kWh]", f"{r.salidas['energia_total_kwh']:g}"])
                w.writerow(["C [COP]", f"{r.salidas['costo_total_cop']:g}"])
        except OSError as error:
            self._error("No se pudo exportar el resultado", error)
            return
        self._registrar(f"Evento 'Exportar resultado': {ruta}")

    def evento_exportar_comparacion(self) -> None:
        """Evento 'Exportar comparacion...'."""
        ruta = filedialog.asksaveasfilename(
            title="Exportar comparacion", defaultextension=".csv",
            initialdir=CARPETA_SALIDAS, initialfile="comparacion.csv", filetypes=[("CSV", "*.csv")],
        )
        if not ruta:
            return
        a, b = self.comparacion["A"], self.comparacion["B"]
        filas = self._filas_comparacion()
        try:
            with open(ruta, "w", newline="", encoding="utf-8-sig") as archivo:
                w = csv.writer(archivo)
                w.writerow(["Campo", "Seleccion A", "Seleccion B", "Diferencia B - A"])
                w.writerows([*fila, ""] for fila in filas)
                if a is not None and b is not None:
                    w.writerow([
                        "Energia total E [kWh]",
                        f"{a.salidas['energia_total_kwh']:g}",
                        f"{b.salidas['energia_total_kwh']:g}",
                        f"{b.salidas['energia_total_kwh'] - a.salidas['energia_total_kwh']:g}",
                    ])
                    w.writerow([
                        "Costo total C [COP]",
                        f"{a.salidas['costo_total_cop']:g}",
                        f"{b.salidas['costo_total_cop']:g}",
                        f"{b.salidas['costo_total_cop'] - a.salidas['costo_total_cop']:g}",
                    ])
        except OSError as error:
            self._error("No se pudo exportar la comparacion", error)
            return
        self._registrar(f"Evento 'Exportar comparacion': {ruta}")


if __name__ == "__main__":
    InterfazEnergia().mainloop()
