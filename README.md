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
