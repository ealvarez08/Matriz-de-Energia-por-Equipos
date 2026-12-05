"""Operaciones de indexacion para matrices de potencia (W)."""

from __future__ import annotations

from collections.abc import Iterable, Sequence

import numpy as np
from numpy.typing import NDArray


class Indexadores:
    """Selecciona filas (intervalos) y columnas (equipos) de una matriz 2D.

    La matriz se copia al construir el objeto. Se permiten potencias cero para
    representar equipos apagados; los valores deben ser numericos y finitos.
    """

    def __init__(self, matriz: Sequence[Sequence[float]] | NDArray[np.floating]) -> None:
        arreglo = np.asarray(matriz)
        if arreglo.ndim != 2 or arreglo.shape[0] == 0 or arreglo.shape[1] == 0:
            raise ValueError("La matriz debe ser rectangular, bidimensional y no vacia.")
        if not np.issubdtype(arreglo.dtype, np.number) or np.issubdtype(
            arreglo.dtype, np.complexfloating
        ):
            raise TypeError("La matriz debe contener valores numericos reales.")

        try:
            self._matriz: NDArray[np.float64] = np.array(arreglo, dtype=np.float64, copy=True)
        except (OverflowError, ValueError) as error:
            raise ValueError("La matriz debe contener valores numericos finitos.") from error
        if not np.all(np.isfinite(self._matriz)):
            raise ValueError("La matriz debe contener valores numericos finitos.")

    @property
    def matriz(self) -> NDArray[np.float64]:
        """Devuelve una copia de la matriz original para evitar cambios externos."""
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
        """Selecciona todas las combinaciones, preservando el orden indicado.

        Los indices repetidos se conservan. Una lista vacia produce una
        submatriz vacia en la dimension correspondiente.
        """
        indices_filas = self._validar_indices(filas, self._matriz.shape[0], "filas")
        indices_columnas = self._validar_indices(columnas, self._matriz.shape[1], "columnas")
        return self._matriz[np.ix_(indices_filas, indices_columnas)].copy()

    @staticmethod
    def _validar_tramo(inicio: int, fin: int, paso: int, limite: int, nombre: str) -> slice:
        valores = (("inicio", inicio), ("fin", fin), ("paso", paso))
        for etiqueta, valor in valores:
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
        """Calcula una mascara booleana sobre las filas de la matriz original.

        Cada fila se conserva cuando su suma sobre todos los equipos es mayor
        o igual al umbral dado en watts.
        """
        if isinstance(umbral_w, (bool, np.bool_)) or not isinstance(
            umbral_w, (int, float, np.integer, np.floating)
        ):
            raise TypeError("El umbral debe ser numerico.")
        umbral = float(umbral_w)
        if not np.isfinite(umbral):
            raise ValueError("El umbral debe ser finito.")
        return np.sum(self._matriz, axis=1) >= umbral

    def mascara_booleana(
        self, umbral_w: float, columnas: Iterable[int]
    ) -> NDArray[np.float64]:
        """Filtra por suma de fila en la matriz original y luego elige columnas.

        El orden es deliberado y reproducible: (1) se suman todas las columnas
        de cada fila de la matriz original; (2) se comparan esas sumas con el
        umbral; (3) a las filas que pasan se les seleccionan las columnas pedidas.
        """
        mascara = self.mascara_filas_por_umbral(umbral_w)
        indices_columnas = self._validar_indices(columnas, self._matriz.shape[1], "columnas")
        return self._matriz[mascara][:, indices_columnas].copy()
