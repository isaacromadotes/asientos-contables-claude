---
name: mod-amortizaciones
description: Diseño (sin código, aún no funciona) de un mod opcional que calcularía las dotaciones de amortización del inmovilizado material e intangible a partir de una tabla de activos. Diseñado para amortización lineal, con degresiva y por unidades como ampliaciones previstas.
author: Isaac Romà
author_url: https://isaacroma.com
version: 0.1.0
license: MIT
requires: asientos-contables
---

# Mod: Amortizaciones

> **Diseño. Aún no funciona.** Este documento describe lo que se quiere construir. No hay código: no lo instales ni esperes ninguno de los resultados descritos. Hoy el núcleo solo da de alta el activo (con aviso para pedir el % de amortización) y no calcula dotaciones.

## Qué añadiría al núcleo

Asientos de dotación a la amortización del inmovilizado material (grupo 21) e intangible (grupo 20).

## Entrada prevista: `tabla_activos.xlsx`

| Código | Descripción | Fecha alta | Valor | % amort | Método | Cuenta activo | Cuenta amort. acum. | Cuenta dotación | Estado |
|--------|-------------|-----------|-------|---------|--------|---------------|---------------------|-----------------|--------|

Métodos: `lineal`, `degresiva`, `unidades`. Estados: `activo`, `baja`, `pendiente`.

## Coeficientes de referencia (tabla simplificada de la AEAT)

| Elemento | % anual máximo | Años máximos |
|----------|----------------|--------------|
| Edificios industriales | 3 % | 68 |
| Instalaciones técnicas | 10 % | 20 |
| Maquinaria | 12 % | 18 |
| Mobiliario | 10 % | 20 |
| Equipos informáticos | 25 % | 8 |
| Elementos de transporte | 16 % | 14 |
| Software | 33 % | 6 |

Son máximos fiscales, no un criterio contable. Comprueba los valores vigentes antes de usarlos.

## Prorrateo previsto

- Alta a mitad de año: prorrateo por días.
- Baja a mitad de año: amortización hasta la fecha de baja y asiento de baja.

## Asiento previsto

```
Debe:  681xxxxx  Amortización del inmovilizado material
Haber: 281xxxxx  Amortización acumulada del inmovilizado material
```

## Salidas previstas

- `dotaciones_AAAA-MM.xlsx`
- `cuadro_amortizacion_AAAA.xlsx`

## Alertas previstas

- Activo totalmente amortizado: sugerir la baja.
- Cinco o más años sin movimiento: revisar.
- Dotación anual muy alta respecto al EBITDA.

## Fuera de alcance

Libertad y amortización acelerada, diferencias entre amortización contable y fiscal, deterioro del inmovilizado y leasing: consultar con el asesor.

---

**Autor:** Isaac Romà · **Licencia:** MIT
