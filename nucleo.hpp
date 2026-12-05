#ifndef NUCLEO_HPP
#define NUCLEO_HPP

#include <vector>

namespace matriz_potencias {

using Matriz = std::vector<std::vector<double>>;

struct Salidas {
    std::vector<double> energia_por_equipo_kwh;
    double energia_total_kwh;
    double costo_total_cop;
    std::vector<double> potencia_total_por_intervalo_w;
};

class Nucleo {
public:
    Nucleo(Matriz potencias_w, double delta_t_h, double costo_unitario_cop_por_kwh);

    std::vector<double> calcular_energia_por_equipo() const;
    double calcular_energia_total() const;
    double calcular_costo_total() const;
    std::vector<double> calcular_potencia_total_por_intervalo() const;
    Salidas calcular_salidas() const;

private:
    Matriz potencias_w_;
    double delta_t_h_;
    double costo_unitario_cop_por_kwh_;
};

}  // namespace matriz_potencias

#endif  // NUCLEO_HPP
