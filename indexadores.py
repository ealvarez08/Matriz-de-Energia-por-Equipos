"""Operaciones de indexacion para la matriz que valida el nucleo C++."""

from __future__ import annotations

from collections.abc import Iterable
import math
from pathlib import Path
from typing import TYPE_CHECKING

import numpy as np
from numpy.typing import NDArray

if TYPE_CHECKING:
    from nucleo_subprocess import NucleoSubprocess


class Indexadores:
    """Selecciona filas y columnas, y delega los calculos al nucleo C++.

    La instancia recibe NucleoSubprocess, que ya procesó el CSV original con
    el ejecutable C++. Por tanto, aquí no se vuelven a validar las restricciones
    de la matriz; solo se validan los parametros de indexacion.
    """

    def __init__(self, nucleo: NucleoSubprocess) -> None:
        self._nucleo = nucleo
        self._matriz: NDArray[np.float64] = nucleo.matriz

    @property
    def matriz(self) -> NDArray[np.float64]:
        """Copia de la matriz original que el nucleo C++ ya validó."""
        return self._matriz.copy()

    @staticmethod
    def _validar_indices(indices: Iterable[int], limite: int, nombre: str) -> NDArray[np.intp]:
        try:
            lista = list(indices)
        except TypeError as error:
            raise TypeError(f"{nombre} debe ser una lista de indices enteros.") from error

        validados: list[int] = []
        for indice in lista:
            if isinstance(indice, (bool, np.bool_)) or not isinstance(indice, (int, np.integer)):
                raise TypeError(f"Cada indice de {nombre} debe ser un entero.")
            if indice < 0 or indice >= limite:
                raise IndexError(f"Indice {indice} fuera de los limites de {nombre} (0 a {limite - 1}).")
            validados.append(int(indice))
        return np.asarray(validados, dtype=np.intp)

    def filas_y_columnas(self, filas: Iterable[int], columnas: Iterable[int]) -> NDArray[np.float64]:
        """Selecciona todas las combinaciones en el orden indicado."""
        indices_filas = self._validar_indices(filas, self._matriz.shape[0], "filas")
        indices_columnas = self._validar_indices(columnas, self._matriz.shape[1], "columnas")
        return self._matriz[np.ix_(indices_filas, indices_columnas)].copy()

    @staticmethod
    def _validar_tramo(inicio: int, fin: int, paso: int, limite: int, nombre: str) -> slice:
        for etiqueta, valor in (("inicio", inicio), ("fin", fin), ("paso", paso)):
            if isinstance(valor, (bool, np.bool_)) or not isinstance(valor, (int, np.integer)):
                raise TypeError(f"El {etiqueta} y el paso de {nombre} deben ser enteros.")
        if paso <= 0:
            raise ValueError(f"El paso de {nombre} debe ser un entero positivo.")
        if inicio < 0 or fin < inicio or fin > limite:
            raise IndexError(f"Tramo de {nombre} invalido: se requiere 0 <= inicio <= fin <= {limite}.")
        return slice(int(inicio), int(fin), int(paso))

    def corte(
        self,
        inicio_fila: int,
        fin_fila: int,
        paso_fila: int,
        inicio_columna: int,
        fin_columna: int,
        paso_columna: int,
    ) -> NDArray[np.float64]:
        """Corta ambos ejes con inicio incluido, fin excluido y paso positivo."""
        filas = self._validar_tramo(
            inicio_fila, fin_fila, paso_fila, self._matriz.shape[0], "filas"
        )
        columnas = self._validar_tramo(
            inicio_columna,
            fin_columna,
            paso_columna,
            self._matriz.shape[1],
            "columnas",
        )
        return self._matriz[filas, columnas].copy()

    def mascara_filas_por_umbral(self, umbral_w: float) -> NDArray[np.bool_]:
        """Suma todas las columnas de cada fila original y compara con umbral."""
        if isinstance(umbral_w, (bool, np.bool_)) or not isinstance(
            umbral_w, (int, float, np.integer, np.floating)
        ):
            raise TypeError("El umbral debe ser numerico.")
        if not math.isfinite(float(umbral_w)):
            raise ValueError("El umbral debe ser finito.")
        return np.sum(self._matriz, axis=1) >= umbral_w

    def mascara_booleana(
        self, umbral_w: float, columnas: Iterable[int]
    ) -> NDArray[np.float64]:
        """Filtra primero filas originales por suma >= umbral y luego columnas."""
        mascara = self.mascara_filas_por_umbral(umbral_w)
        indices_columnas = self._validar_indices(columnas, self._matriz.shape[1], "columnas")
        return self._matriz[mascara][:, indices_columnas].copy()

    def calcular_seleccionada(
        self,
        matriz: NDArray[np.float64],
        csv_entrada: str | Path | None = None,
        csv_salida: str | Path | None = None,
    ) -> dict[str, object]:
        """Entrega la seleccion al nucleo; C++ calcula y escribe el CSV de salida."""
        return self._nucleo.calcular_seleccionada(matriz, csv_entrada, csv_salida)
