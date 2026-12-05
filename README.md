# Matriz de potencias

Programa de consola en C++ para calcular la energia por equipo, la energia total, el costo y la potencia total por intervalo a partir de una matriz de potencias.

## Requisitos

- Compilador compatible con C++17, como GCC (`g++`).

## Compilar

Desde la carpeta del proyecto:

```powershell
g++ -std=c++17 -Wall -Wextra -pedantic main.cpp nucleo.cpp -o matriz_potencias.exe
```

## Ejecutar

```powershell
./matriz_potencias.exe potencias_ejemplo.csv 1 100
```

Los argumentos son la ruta al CSV, `deltaT` en horas y el costo unitario en COP/kWh.

El CSV no lleva encabezado: cada fila representa un intervalo de tiempo y cada columna un equipo. Las potencias se expresan en watts y deben ser valores positivos.

## Archivos principales

- `nucleo.hpp` y `nucleo.cpp`: clase de cálculo y validación de entradas.
- `main.cpp`: programa de consola que lee el CSV y presenta los resultados.
- `potencias_ejemplo.csv`: matriz pequeña para probar el programa.

## Indexadores en Python

Instala NumPy desde la carpeta del proyecto:

```powershell
python -m pip install -r requirements.txt
```

`indexadores.py` contiene la clase `Indexadores` y ofrece tres operaciones:

- `filas_y_columnas(filas, columnas)`: selecciona todas las combinaciones de indices en el orden indicado.
- `corte(inicio_fila, fin_fila, paso_fila, inicio_columna, fin_columna, paso_columna)`: usa inicio incluido, fin excluido y pasos positivos; valida que los tramos esten dentro de la matriz.
- `mascara_booleana(umbral_w, columnas)`: primero suma **todas las columnas de cada fila de la matriz original** y conserva filas cuya suma sea mayor o igual al umbral; despues selecciona las columnas indicadas. Este orden hace que el filtro sea reproducible.

Ejemplo:

```python
import numpy as np
from indexadores import Indexadores

potencias = np.array([
    [100, 200,   0],
    [200, 100,  50],
    [  0, 300, 100],
    [100,   0,  50],
])
indices = Indexadores(potencias)

print(indices.filas_y_columnas([0, 2], [0, 2]))
print(indices.corte(0, 4, 2, 0, 3, 1))
print(indices.mascara_booleana(350, [0, 1, 2]))
```
