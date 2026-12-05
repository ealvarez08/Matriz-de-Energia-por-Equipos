#include "nucleo.hpp"

#include <fstream>
#include <iomanip>
#include <iostream>
#include <sstream>
#include <stdexcept>
#include <string>
#include <vector>

namespace {

matriz_potencias::Matriz leer_csv(const std::string& ruta) {
    std::ifstream archivo(ruta);
    if (!archivo) {
        throw std::runtime_error("No se pudo abrir el archivo CSV: " + ruta);
    }

    matriz_potencias::Matriz matriz;
    std::string linea;
    std::size_t numero_linea = 0;
    while (std::getline(archivo, linea)) {
        ++numero_linea;
        if (linea.empty()) {
            continue;
        }

        std::stringstream flujo(linea);
        std::string celda;
        std::vector<double> fila;
        while (std::getline(flujo, celda, ',')) {
            std::size_t caracteres_leidos = 0;
            double valor;
            try {
                valor = std::stod(celda, &caracteres_leidos);
            } catch (const std::exception&) {
                throw std::runtime_error("Dato no numerico en la linea " + std::to_string(numero_linea) + ".");
            }
            if (caracteres_leidos != celda.size()) {
                throw std::runtime_error("Dato no numerico en la linea " + std::to_string(numero_linea) + ".");
            }
            fila.push_back(valor);
        }
        matriz.push_back(std::move(fila));
    }
    return matriz;
}

double leer_numero(const char* texto, const std::string& nombre) {
    std::size_t caracteres_leidos = 0;
    double valor;
    try {
        valor = std::stod(texto, &caracteres_leidos);
    } catch (const std::exception&) {
        throw std::runtime_error(nombre + " debe ser numerico.");
    }
    if (caracteres_leidos != std::string(texto).size()) {
        throw std::runtime_error(nombre + " debe ser numerico.");
    }
    return valor;
}

}  // namespace

int main(int argc, char* argv[]) {
    if (argc != 4) {
        std::cerr << "Uso: " << argv[0] << " <archivo.csv> <deltaT_h> <c_COP_por_kWh>\n"
                  << "Ejemplo: " << argv[0] << " potencias_ejemplo.csv 1 100\n";
        return 1;
    }

    try {
        const auto matriz = leer_csv(argv[1]);
        const double delta_t_h = leer_numero(argv[2], "deltaT");
        const double costo_unitario = leer_numero(argv[3], "c");
        const matriz_potencias::Nucleo nucleo(matriz, delta_t_h, costo_unitario);
        const auto salidas = nucleo.calcular_salidas();

        std::cout << std::fixed << std::setprecision(4);
        std::cout << "Energia por equipo [kWh]:";
        for (std::size_t j = 0; j < salidas.energia_por_equipo_kwh.size(); ++j) {
            std::cout << "\n  Equipo " << j + 1 << ": " << salidas.energia_por_equipo_kwh[j];
        }
        std::cout << "\nEnergia total [kWh]: " << salidas.energia_total_kwh
                  << "\nCosto total [COP]: " << salidas.costo_total_cop
                  << "\nPotencia total por intervalo [W]:";
        for (std::size_t i = 0; i < salidas.potencia_total_por_intervalo_w.size(); ++i) {
            std::cout << "\n  Intervalo " << i + 1 << ": " << salidas.potencia_total_por_intervalo_w[i];
        }
        std::cout << '\n';
    } catch (const std::exception& error) {
        std::cerr << "Error: " << error.what() << '\n';
        return 1;
    }

    return 0;
}
