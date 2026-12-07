"""Pruebas de unittest para el núcleo C++ y las operaciones de indexación."""

from __future__ import annotations

import os
from pathlib import Path
import shlex
import shutil
import subprocess
import tempfile
import unittest

import numpy as np

from indexadores import Indexadores
from interfaz import InterfazEnergia
from nucleo_subprocess import ErrorNucleo, NucleoSubprocess


PROYECTO = Path(__file__).resolve().parent


class PruebasMatrizEnergia(unittest.TestCase):
    """Comprueba salidas del ejecutable y los indexadores con el CSV de ejemplo."""

    @classmethod
    def setUpClass(cls) -> None:
        cls.directorio_compilacion = tempfile.TemporaryDirectory(prefix="pruebas_matriz_cpp_")
        carpeta = Path(cls.directorio_compilacion.name)
        nombre_ejecutable = "matriz_potencias.exe" if os.name == "nt" else "matriz_potencias"
        cls.ejecutable = carpeta / nombre_ejecutable

        configurado = os.environ.get("CXX")
        compilador = shlex.split(configurado) if configurado else None
        if not compilador:
            encontrado = shutil.which("g++") or shutil.which("clang++") or shutil.which("c++")
            if encontrado is None:
                cls.directorio_compilacion.cleanup()
                raise unittest.SkipTest("Se necesita un compilador C++17 (g++, clang++ o c++).")
            compilador = [encontrado]

        comando = [
            *compilador,
            "-std=c++17",
            "-Wall",
            "-Wextra",
            "-pedantic",
            str(PROYECTO / "main.cpp"),
            str(PROYECTO / "nucleo.cpp"),
            "-o",
            str(cls.ejecutable),
        ]
        try:
            subprocess.run(comando, check=True, capture_output=True, text=True)
        except (OSError, subprocess.CalledProcessError) as error:
            cls.directorio_compilacion.cleanup()
            detalle = getattr(error, "stderr", None) or str(error)
            raise RuntimeError(f"No se pudo compilar el núcleo C++:\n{detalle}") from error

    @classmethod
    def tearDownClass(cls) -> None:
        cls.directorio_compilacion.cleanup()

    def setUp(self) -> None:
        self.directorio_temporal = tempfile.TemporaryDirectory(prefix="prueba_matriz_")
        self.carpeta = Path(self.directorio_temporal.name)
        self.nucleo = NucleoSubprocess(
            PROYECTO / "potencias_ejemplo.csv",
            self.carpeta / "original_resultado.csv",
            delta_t_h=1,
            costo_unitario_cop_por_kwh=800,
            ejecutable=self.ejecutable,
        )
        self.indexadores = Indexadores(self.nucleo)

    def tearDown(self) -> None:
        self.directorio_temporal.cleanup()

    def calcular(self, matriz: np.ndarray, nombre: str) -> dict[str, object]:
        """Envía una selección al núcleo y mantiene sus CSV dentro del temporal."""
        return self.indexadores.calcular_seleccionada(
            matriz,
            self.carpeta / f"{nombre}_entrada.csv",
            self.carpeta / f"{nombre}_resultado.csv",
        )

    def test_matriz_completa(self) -> None:
        salidas = self.nucleo.salidas_originales
        np.testing.assert_allclose(salidas["energia_por_equipo_kwh"], [0.4, 0.6, 0.2])
        self.assertAlmostEqual(salidas["energia_total_kwh"], 1.2)
        self.assertAlmostEqual(salidas["costo_total_cop"], 960)
        np.testing.assert_allclose(salidas["potencia_total_por_intervalo_w"], [300, 350, 400, 150])

    def test_filas_y_columnas_y_sus_resultados(self) -> None:
        matriz = self.indexadores.filas_y_columnas([0, 2], [0, 2])
        np.testing.assert_array_equal(matriz, [[100, 0], [0, 100]])
        salidas = self.calcular(matriz, "filas_columnas")
        self.assertAlmostEqual(salidas["energia_total_kwh"], 0.2)
        self.assertAlmostEqual(salidas["costo_total_cop"], 160)

    def test_corte_periodico_incluye_inicio_y_excluye_fin(self) -> None:
        matriz = self.indexadores.corte(0, 4, 2, 0, 3, 1)
        np.testing.assert_array_equal(matriz, [[100, 200, 0], [0, 300, 100]])

    def test_mascara_usa_suma_de_todos_los_equipos(self) -> None:
        mascara = self.indexadores.mascara_filas_por_umbral(350)
        np.testing.assert_array_equal(mascara, [False, True, True, False])
        matriz = self.indexadores.mascara_booleana(350, [0, 1, 2])
        np.testing.assert_array_equal(matriz, [[200, 100, 50], [0, 300, 100]])
        salidas = self.calcular(matriz, "mascara")
        self.assertAlmostEqual(salidas["energia_total_kwh"], 0.75)
        self.assertAlmostEqual(salidas["costo_total_cop"], 600)

    def test_seleccion_de_un_dato(self) -> None:
        matriz = self.indexadores.filas_y_columnas([1], [1])
        np.testing.assert_array_equal(matriz, [[100]])
        salidas = self.calcular(matriz, "un_dato")
        self.assertAlmostEqual(salidas["energia_total_kwh"], 0.1)

    def test_seleccion_vacia_es_rechazada_por_cpp(self) -> None:
        matriz = self.indexadores.filas_y_columnas([], [0])
        with self.assertRaisesRegex(ErrorNucleo, "tabla CSV esta vacia"):
            self.calcular(matriz, "vacia")

    def test_entradas_invalidas(self) -> None:
        with self.subTest("umbral no numérico"):
            with self.assertRaises(ValueError):
                InterfazEnergia._leer_numero("letras", "El umbral")

        with self.subTest("paso cero"):
            with self.assertRaisesRegex(ValueError, "paso.*positivo"):
                self.indexadores.corte(0, 4, 0, 0, 3, 1)

        with self.subTest("delta t negativo"):
            with self.assertRaisesRegex(ErrorNucleo, "deltaT"):
                NucleoSubprocess(
                    PROYECTO / "potencias_ejemplo.csv",
                    self.carpeta / "delta_negativo.csv",
                    delta_t_h=-1,
                    costo_unitario_cop_por_kwh=800,
                    ejecutable=self.ejecutable,
                )

    def test_campos_enteros_aceptan_coma_decimal_solo_si_es_entero(self) -> None:
        self.assertEqual(InterfazEnergia._leer_entero("2,0", "Paso"), 2)
        for valor in ("2,5", "texto", "nan"):
            with self.subTest(valor=valor):
                with self.assertRaises(ValueError):
                    InterfazEnergia._leer_entero(valor, "Paso")

    def test_cpp_rechaza_resultados_que_desbordan(self) -> None:
        entrada = self.carpeta / "desbordamiento.csv"
        entrada.write_text("1e308,1e308\n", encoding="utf-8")
        with self.assertRaisesRegex(ErrorNucleo, "exceden el rango"):
            NucleoSubprocess(
                entrada,
                self.carpeta / "desbordamiento_resultado.csv",
                delta_t_h=1,
                costo_unitario_cop_por_kwh=800,
                ejecutable=self.ejecutable,
            )

    def test_csv_no_rectangular_es_rechazado(self) -> None:
        entrada = self.carpeta / "no_rectangular.csv"
        entrada.write_text("100,200\n300\n", encoding="utf-8")
        with self.assertRaisesRegex(ErrorNucleo, "columnas"):
            NucleoSubprocess(
                entrada,
                self.carpeta / "no_rectangular_resultado.csv",
                delta_t_h=1,
                costo_unitario_cop_por_kwh=800,
                ejecutable=self.ejecutable,
            )

    def test_csv_con_datos_vacios_es_rechazado(self) -> None:
        casos = {
            "celda intermedia vacía": "100,,200\n",
            "celda final vacía": "100,200,\n",
            "fila vacía": "100,200\n\n300,400\n",
        }
        for nombre, contenido in casos.items():
            with self.subTest(caso=nombre):
                entrada = self.carpeta / "vacios.csv"
                entrada.write_text(contenido, encoding="utf-8")
                with self.assertRaises(ErrorNucleo):
                    NucleoSubprocess(
                        entrada,
                        self.carpeta / "vacios_resultado.csv",
                        delta_t_h=1,
                        costo_unitario_cop_por_kwh=800,
                        ejecutable=self.ejecutable,
                    )

    def test_otra_matriz_y_otros_parametros(self) -> None:
        entrada = self.carpeta / "otra_matriz.csv"
        entrada.write_text("500,0\n100,400\n0,250\n", encoding="utf-8")
        otro_nucleo = NucleoSubprocess(
            entrada,
            self.carpeta / "otra_matriz_resultado.csv",
            delta_t_h=0.5,
            costo_unitario_cop_por_kwh=1000,
            ejecutable=self.ejecutable,
        )
        salidas = otro_nucleo.salidas_originales
        np.testing.assert_allclose(salidas["energia_por_equipo_kwh"], [0.3, 0.325])
        self.assertAlmostEqual(salidas["energia_total_kwh"], 0.625)
        self.assertAlmostEqual(salidas["costo_total_cop"], 625)
        np.testing.assert_allclose(salidas["potencia_total_por_intervalo_w"], [500, 500, 250])


if __name__ == "__main__":
    unittest.main()
