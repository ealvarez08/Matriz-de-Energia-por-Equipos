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

## Archivos principales

- `nucleo.hpp` y `nucleo.cpp`: validación y cálculos en C++.
- `main.cpp`: ejecutable C++ que lee y escribe el contrato CSV.
- `nucleo_subprocess.py`: invocación del núcleo y manejo de los CSV mediante `subprocess`.
- `indexadores.py`: operaciones de indexación en NumPy; no calcula energía ni costos.
- `potencias_ejemplo.csv`: matriz numérica pequeña para probar el núcleo.
