"""Comunicacion con el ejecutable C++ mediante archivos CSV y subprocess."""

from __future__ import annotations

import csv
import shutil
import subprocess
import tempfile
from pathlib import Path

import numpy as np
from numpy.typing import ArrayLike, NDArray


class ErrorNucleo(RuntimeError):
    """Error devuelto por el nucleo C++ o por el contrato de archivos CSV."""


class NucleoSubprocess:
    """Invoca el nucleo C++ usando CSV, deltaT y tarifa.

    El CSV original se procesa primero en C++. Solo despues de una respuesta
    exitosa se carga como NumPy para que Indexadores trabaje con la matriz
    validada. Para cada submatriz, se crea un CSV temporal y se vuelve a invocar
    el ejecutable; los calculos permanecen en C++.
    """

    def __init__(
        self,
        csv_entrada: str | Path,
        csv_salida: str | Path,
        delta_t_h: float,
        costo_unitario_cop_por_kwh: float,
        ejecutable: str | Path = "matriz_potencias.exe",
    ) -> None:
        self._csv_entrada = Path(csv_entrada).resolve()
        self._csv_salida = Path(csv_salida).resolve()
        if self._csv_entrada == self._csv_salida:
            raise ValueError("Los CSV de entrada y salida deben ser archivos distintos.")
        self._delta_t_h = delta_t_h
        self._costo_unitario = costo_unitario_cop_por_kwh

        ruta_ejecutable = Path(ejecutable)
        if ruta_ejecutable.is_absolute() or ruta_ejecutable.parent != Path("."):
            self._ejecutable = ruta_ejecutable.resolve()
        else:
            encontrado = shutil.which(str(ruta_ejecutable))
            ruta_del_proyecto = Path(__file__).resolve().parent / ruta_ejecutable
            if ruta_del_proyecto.is_file():
                self._ejecutable = ruta_del_proyecto
            else:
                self._ejecutable = Path(encontrado).resolve() if encontrado else ruta_ejecutable.resolve()

        self._ejecutar(self._csv_entrada, self._csv_salida)

        # El CSV ya fue validado por C++; NumPy solo lo convierte para indexarlo.
        try:
            self._matriz: NDArray[np.float64] = np.loadtxt(
                self._csv_entrada, delimiter=",", dtype=np.float64, ndmin=2
            )
        except (OSError, ValueError) as error:
            raise ErrorNucleo(f"No se pudo cargar en NumPy el CSV validado: {error}") from error

        self._salidas_originales = self._leer_csv_salida(
            self._csv_salida, self._matriz.shape[0], self._matriz.shape[1]
        )

    @property
    def matriz(self) -> NDArray[np.float64]:
        """Matriz del CSV original, disponible despues de validarla en C++."""
        return self._matriz.copy()

    @property
    def salidas_originales(self) -> dict[str, object]:
        """Resultados que C++ escribio para el CSV original."""
        return self._copiar_salidas(self._salidas_originales)

    def calcular_seleccionada(
        self,
        matriz: ArrayLike,
        csv_entrada: str | Path | None = None,
        csv_salida: str | Path | None = None,
    ) -> dict[str, object]:
        """Guarda la seleccion en CSV, la procesa en C++ y lee sus cuatro filas.

        Si se indican rutas, los CSV quedan disponibles para la interfaz. Si se
        omiten, se usan archivos temporales que se eliminan al terminar.
        """
        arreglo = np.asarray(matriz)
        if (csv_entrada is None) != (csv_salida is None):
            raise ValueError("Indica tanto el CSV de entrada como el de salida, o ninguno.")

        if csv_entrada is not None and csv_salida is not None:
            ruta_entrada = Path(csv_entrada).resolve()
            ruta_salida = Path(csv_salida).resolve()
            self._escribir_y_procesar(arreglo, ruta_entrada, ruta_salida)
            return self._leer_csv_salida(ruta_salida, arreglo.shape[0], arreglo.shape[1])

        with tempfile.TemporaryDirectory(prefix="matriz_potencias_") as carpeta_temporal:
            ruta_entrada = Path(carpeta_temporal) / "seleccion.csv"
            ruta_salida = Path(carpeta_temporal) / "resultados.csv"
            self._escribir_y_procesar(arreglo, ruta_entrada, ruta_salida)
            return self._leer_csv_salida(ruta_salida, arreglo.shape[0], arreglo.shape[1])

    def _escribir_y_procesar(self, matriz: NDArray, csv_entrada: Path, csv_salida: Path) -> None:
        if matriz.ndim != 2:
            raise ErrorNucleo("La seleccion debe ser una tabla bidimensional.")
        if csv_entrada == csv_salida:
            raise ValueError("Los CSV de entrada y salida deben ser archivos distintos.")
        try:
            np.savetxt(csv_entrada, matriz, delimiter=",", fmt="%.17g")
        except (OSError, TypeError, ValueError) as error:
            raise ErrorNucleo(f"No se pudo escribir el CSV de la seleccion: {error}") from error
        self._ejecutar(csv_entrada, csv_salida)

    def _ejecutar(self, csv_entrada: Path, csv_salida: Path) -> None:
        csv_salida.unlink(missing_ok=True)
        comando = [
            str(self._ejecutable),
            str(csv_entrada),
            str(csv_salida),
            str(self._delta_t_h),
            str(self._costo_unitario),
        ]
        try:
            resultado = subprocess.run(comando, capture_output=True, text=True, check=False)
        except OSError as error:
            raise ErrorNucleo(f"No se pudo iniciar el nucleo C++ ({self._ejecutable}): {error}") from error

        if resultado.returncode != 0:
            mensaje = resultado.stderr.strip() or resultado.stdout.strip()
            raise ErrorNucleo(mensaje or f"El nucleo C++ termino con codigo {resultado.returncode}.")
        if not csv_salida.is_file():
            raise ErrorNucleo("El nucleo C++ termino sin crear el CSV de salida.")

    @staticmethod
    def _leer_csv_salida(
        ruta: Path, cantidad_intervalos: int, cantidad_equipos: int
    ) -> dict[str, object]:
        try:
            with ruta.open("r", newline="", encoding="utf-8") as archivo:
                filas = list(csv.reader(archivo))
        except OSError as error:
            raise ErrorNucleo(f"No se pudo leer el CSV de salida: {error}") from error

        anchos_esperados = [cantidad_equipos, 1, 1, cantidad_intervalos]
        if len(filas) != 4 or [len(fila) for fila in filas] != anchos_esperados:
            raise ErrorNucleo("El CSV de salida no cumple el contrato de cuatro filas.")
        try:
            valores = [[float(celda) for celda in fila] for fila in filas]
        except ValueError as error:
            raise ErrorNucleo("El CSV de salida contiene un valor no numerico.") from error

        return {
            "energia_por_equipo_kwh": np.asarray(valores[0], dtype=np.float64),
            "energia_total_kwh": valores[1][0],
            "costo_total_cop": valores[2][0],
            "potencia_total_por_intervalo_w": np.asarray(valores[3], dtype=np.float64),
        }

    @staticmethod
    def _copiar_salidas(salidas: dict[str, object]) -> dict[str, object]:
        return {
            nombre: valor.copy() if isinstance(valor, np.ndarray) else valor
            for nombre, valor in salidas.items()
        }
