#include "nucleo.hpp"

#include <cmath>
#include <stdexcept>
#include <utility>

namespace matriz_potencias {

Nucleo::Nucleo(Matriz potencias_w, double delta_t_h, double costo_unitario_cop_por_kwh)
    : potencias_w_(std::move(potencias_w)),
      delta_t_h_(delta_t_h),
      costo_unitario_cop_por_kwh_(costo_unitario_cop_por_kwh) {
    if (potencias_w_.empty() || potencias_w_.front().empty()) {
        throw std::invalid_argument("La matriz de potencias debe ser no vacia.");
    }
    if (!std::isfinite(delta_t_h_) || delta_t_h_ <= 0.0) {
        throw std::invalid_argument("deltaT debe ser finito y mayor que cero.");
    }
    if (!std::isfinite(costo_unitario_cop_por_kwh_) || costo_unitario_cop_por_kwh_ <= 0.0) {
        throw std::invalid_argument("El costo unitario debe ser finito y mayor que cero.");
    }

    const std::size_t cantidad_equipos = potencias_w_.front().size();
    for (const auto& fila : potencias_w_) {
        if (fila.size() != cantidad_equipos) {
            throw std::invalid_argument("La matriz de potencias debe ser rectangular.");
        }
        for (const double potencia : fila) {
            if (!std::isfinite(potencia) || potencia < 0.0) {
                throw std::invalid_argument("Cada potencia debe ser finita y mayor o igual que cero.");
            }
        }
    }
}

std::vector<double> Nucleo::calcular_energia_por_equipo() const {
    const std::size_t cantidad_equipos = potencias_w_.front().size();
    std::vector<double> energia(cantidad_equipos, 0.0);
    for (const auto& fila : potencias_w_) {
        for (std::size_t j = 0; j < cantidad_equipos; ++j) {
            energia[j] += fila[j];
        }
    }
    for (double& valor : energia) {
        valor *= delta_t_h_ / 1000.0;
    }
    return energia;
}

double Nucleo::calcular_energia_total() const {
    const auto energia = calcular_energia_por_equipo();
    double total = 0.0;
    for (const double valor : energia) {
        total += valor;
    }
    return total;
}

double Nucleo::calcular_costo_total() const {
    return costo_unitario_cop_por_kwh_ * calcular_energia_total();
}

std::vector<double> Nucleo::calcular_potencia_total_por_intervalo() const {
    std::vector<double> potencia(potencias_w_.size(), 0.0);
    for (std::size_t i = 0; i < potencias_w_.size(); ++i) {
        for (const double valor : potencias_w_[i]) {
            potencia[i] += valor;
        }
    }
    return potencia;
}

Salidas Nucleo::calcular_salidas() const {
    Salidas salidas;
    salidas.energia_por_equipo_kwh = calcular_energia_por_equipo();
    salidas.energia_total_kwh = calcular_energia_total();
    salidas.costo_total_cop = costo_unitario_cop_por_kwh_ * salidas.energia_total_kwh;
    salidas.potencia_total_por_intervalo_w = calcular_potencia_total_por_intervalo();

    const auto todos_finitos = [](const std::vector<double>& valores) {
        for (const double valor : valores) {
            if (!std::isfinite(valor)) {
                return false;
            }
        }
        return true;
    };
    if (!todos_finitos(salidas.energia_por_equipo_kwh) ||
        !std::isfinite(salidas.energia_total_kwh) ||
        !std::isfinite(salidas.costo_total_cop) ||
        !todos_finitos(salidas.potencia_total_por_intervalo_w)) {
        throw std::overflow_error("Los resultados exceden el rango numerico permitido.");
    }
    return salidas;
}

}  // namespace matriz_potencias
