#include "nucleo.hpp"

#include <cmath>
#include <cctype>
#include <fstream>
#include <iomanip>
#include <iostream>
#include <locale>
#include <sstream>
#include <stdexcept>
#include <string>
#include <vector>

namespace {

double leer_numero(const std::string& texto, const std::string& descripcion) {
    std::size_t caracteres_leidos = 0;
    double valor;
    try {
        valor = std::stod(texto, &caracteres_leidos);
    } catch (const std::exception&) {
        throw std::runtime_error(descripcion + " debe ser numerico.");
    }
    while (caracteres_leidos < texto.size() &&
           std::isspace(static_cast<unsigned char>(texto[caracteres_leidos]))) {
        ++caracteres_leidos;
    }
    if (caracteres_leidos != texto.size() || !std::isfinite(valor)) {
        throw std::runtime_error(descripcion + " debe ser un numero finito.");
    }
    return valor;
}

matriz_potencias::Matriz leer_csv(const std::string& ruta) {
    std::ifstream archivo(ruta);
    if (!archivo) {
        throw std::runtime_error("No se pudo abrir el CSV de entrada: " + ruta);
    }

    matriz_potencias::Matriz matriz;
    std::string linea;
    std::size_t numero_linea = 0;
    std::size_t cantidad_columnas = 0;
    while (std::getline(archivo, linea)) {
        ++numero_linea;
        if (linea.empty()) {
            throw std::runtime_error("La linea " + std::to_string(numero_linea) + " esta vacia.");
        }
        if (linea.back() == ',') {
            throw std::runtime_error("Falta un dato al final de la linea " + std::to_string(numero_linea) + ".");
        }

        std::stringstream flujo(linea);
        std::string celda;
        std::vector<double> fila;
        while (std::getline(flujo, celda, ',')) {
            const double valor = leer_numero(celda, "El dato de la linea " + std::to_string(numero_linea));
            fila.push_back(valor);
        }

        if (fila.empty()) {
            throw std::runtime_error("La linea " + std::to_string(numero_linea) + " no contiene datos.");
        }
        if (matriz.empty()) {
            cantidad_columnas = fila.size();
        } else if (fila.size() != cantidad_columnas) {
            throw std::runtime_error("La fila " + std::to_string(numero_linea) +
                                     " tiene " + std::to_string(fila.size()) +
                                     " columnas; se esperaban " + std::to_string(cantidad_columnas) + ".");
        }
        matriz.push_back(std::move(fila));
    }

    if (matriz.empty()) {
        throw std::runtime_error("La tabla CSV esta vacia.");
    }
    return matriz;
}

void escribir_fila(std::ofstream& archivo, const std::vector<double>& valores) {
    for (std::size_t i = 0; i < valores.size(); ++i) {
        if (i > 0) {
            archivo << ',';
        }
        archivo << valores[i];
    }
    archivo << '\n';
}

void escribir_csv_salida(const std::string& ruta, const matriz_potencias::Salidas& salidas) {
    std::ofstream archivo(ruta, std::ios::trunc);
    if (!archivo) {
        throw std::runtime_error("No se pudo crear el CSV de salida: " + ruta);
    }
    archivo.imbue(std::locale::classic());
    archivo << std::setprecision(17);

    escribir_fila(archivo, salidas.energia_por_equipo_kwh);
    escribir_fila(archivo, {salidas.energia_total_kwh});
    escribir_fila(archivo, {salidas.costo_total_cop});
    escribir_fila(archivo, salidas.potencia_total_por_intervalo_w);

    if (!archivo) {
        throw std::runtime_error("No se pudieron escribir todos los resultados en el CSV de salida.");
    }
}

}  // namespace

int main(int argc, char* argv[]) {
    if (argc != 5) {
        std::cerr << "Uso: " << argv[0]
                  << " <entrada.csv> <salida.csv> <deltaT_h> <c_COP_por_kWh>\n";
        return 1;
    }

    try {
        const auto matriz = leer_csv(argv[1]);
        const double delta_t_h = leer_numero(argv[3], "deltaT");
        const double costo_unitario = leer_numero(argv[4], "c");
        const matriz_potencias::Nucleo nucleo(matriz, delta_t_h, costo_unitario);
        escribir_csv_salida(argv[2], nucleo.calcular_salidas());
    } catch (const std::exception& error) {
        std::cerr << "Error: " << error.what() << '\n';
        return 2;
    }

    return 0;
}
