# Matriz de potencias

Proyecto con núcleo de cálculo en C++ y operaciones de indexación en Python/NumPy. Python se comunica con el núcleo únicamente mediante `subprocess` y archivos CSV.

## Requisitos

- Compilador C++17, por ejemplo GCC (`g++`).
- Python 3 y NumPy (`python -m pip install -r requirements.txt`).

## Compilar el núcleo

Desde la carpeta del proyecto:

```powershell
# Si GCC se instaló con MSYS2 en Windows y g++ no aparece en PATH:
$env:PATH = "C:\msys64\ucrt64\bin;$env:PATH"

g++ -std=c++17 -Wall -Wextra -pedantic -static -static-libgcc -static-libstdc++ main.cpp nucleo.cpp -o matriz_potencias.exe
```

## Contrato de archivos del núcleo

El ejecutable recibe, en este orden, el CSV de entrada, el CSV de salida, `deltaT` en horas y el costo unitario `c` en COP/kWh:

```powershell
./matriz_potencias.exe potencias_ejemplo.csv resultados.csv 1 800
```

El CSV de entrada no tiene encabezados: cada fila representa un intervalo, cada columna un equipo y cada celda una potencia en W. Los valores deben ser números finitos no negativos; se permiten ceros, como en el ejemplo de indexación. El núcleo rechaza archivos vacíos, filas con distinto número de columnas, datos no numéricos, potencias negativas y valores inválidos de `deltaT` o `c`.

El núcleo crea un CSV de salida de cuatro filas, sin encabezados:

1. Energía por equipo `Ej [kWh]`, una columna por equipo.
2. Energía total `E [kWh]`.
3. Costo total `C [COP]`.
4. Potencia total por intervalo `Pi [W]`, una columna por intervalo.

Si ocurre un error, C++ escribe un mensaje claro en `stderr` y termina con código distinto de cero.

## Flujo Python y C++

`NucleoSubprocess` ejecuta primero el CSV original en C++. Solo si el proceso termina correctamente carga ese mismo CSV como matriz NumPy. `Indexadores` recibe esa instancia y puede aplicar filas/columnas explícitas, cortes y máscara booleana. Para calcular una submatriz, `Indexadores.calcular_seleccionada(...)` la entrega a `NucleoSubprocess`, que la guarda en CSV y la pasa al proceso C++. Puedes proporcionar rutas de entrada/salida para conservar esos archivos; si no, se usan archivos temporales. Python no calcula energías ni costos.

```python
from indexadores import Indexadores
from nucleo_subprocess import ErrorNucleo, NucleoSubprocess

try:
    nucleo = NucleoSubprocess(
        "potencias_ejemplo.csv",
        "resultados.csv",
        delta_t_h=1,
        costo_unitario_cop_por_kwh=800,
        ejecutable="matriz_potencias.exe",
    )
    indices = Indexadores(nucleo)
    seleccion = indices.filas_y_columnas([0, 2], [0, 2])
    salidas = indices.calcular_seleccionada(
        seleccion,
        "seleccion.csv",
        "resultados_seleccion.csv",
    )
    print(salidas)
except ErrorNucleo as error:
    print(f"No se pudo procesar la matriz: {error}")
```

La máscara sigue este orden reproducible: suma todas las columnas de cada fila de la matriz original; conserva las filas cuya suma sea mayor o igual al umbral en W; finalmente elige las columnas solicitadas.

## Interfaz gráfica

Después de compilar el núcleo, ejecute desde la carpeta del proyecto:

```powershell
python -m pip install -r requirements.txt
python interfaz.py
```

`interfaz.py` (Tkinter + Matplotlib) solo coordina eventos y muestra resultados: cada botón le ordena a `Indexadores` la operación y luego le entrega la selección a C++ con `calcular_seleccionada`. Python no calcula energías ni costos. Cada indexador tiene un propósito práctico:

| Pestaña | Propósito | Operación |
|---|---|---|
| Equipos e intervalos | Analizar equipos y horas concretos, en el orden elegido | `filas_y_columnas` (`np.ix_`) |
| Muestreo periódico | Revisar un tramo tomando un intervalo cada N | `corte` (`inicio:fin:paso`) |
| Alto consumo | Analizar solo los intervalos cuya potencia total es >= umbral en W | `mascara_booleana` |

| Evento (botón) | Acción |
|---|---|
| Cargar CSV / Caso de verificación | C++ valida la matriz y calcula la matriz completa |
| Aplicar | C++ vuelve a procesar la matriz con el nuevo `deltaT` y tarifa |
| Renombrar | Asocia nombres a los índices de las columnas |
| Analizar … | Indexadores selecciona y C++ calcula Ej, E, C y Pi |
| Guardar como A / B | Guarda el análisis para la pestaña de comparación |
| Exportar resultado / comparación | Escribe un CSV con la selección y sus resultados |

La pestaña "Indices y nombres" muestra la relación índice ↔ equipo/intervalo, y "Registro de eventos" muestra cada operación de indexación y cada llamada al ejecutable C++. Los CSV intercambiados con C++ se guardan en `salidas/`.

### Reproducir la verificación

Pulse **Caso de verificación** (Δt = 1 h, c = 800 COP/kWh):

| Prueba | Cómo | Resultado esperado |
|---|---|---|
| Matriz completa | Al cargar | A = 0,4; B = 0,6; C = 0,2 kWh; E = 1,2 kWh; C = 960 COP |
| Filas y columnas | Intervalos 0, 2 y equipos 0, 2 | `[[100, 0], [0, 100]]`; 0,2 kWh; 160 COP |
| Corte | Intervalos 0, 4, 2 | Intervalos 0 y 2 |
| Máscara | Umbral 350 W, todos los equipos | Intervalos 1 y 2; 0,75 kWh; 600 COP |
| Un solo dato | Intervalo 1, equipo 1 | `[[100]]`; 0,1 kWh |
| Selección vacía | Sin intervalos, o umbral 9999 W | C++ la rechaza: "La tabla CSV esta vacia." |
| Entradas inválidas | Δt negativo, paso 0, umbral con letras, CSV con texto, negativos o filas desiguales | Mensaje de error, sin calcular |

## Archivos principales

- `nucleo.hpp` y `nucleo.cpp`: validación y cálculos en C++.
- `main.cpp`: ejecutable C++ que lee y escribe el contrato CSV.
- `nucleo_subprocess.py`: invocación del núcleo y manejo de los CSV mediante `subprocess`.
- `indexadores.py`: operaciones de indexación en NumPy; no calcula energía ni costos.
- `interfaz.py`: interfaz gráfica con eventos, gráfica, comparación y exportación.
- `potencias_ejemplo.csv`: matriz numérica pequeña para probar el núcleo.
