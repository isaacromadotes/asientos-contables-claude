---
name: mod-cashflow
description: Diseño (sin código, aún no funciona) de un mod opcional que prepararía un borrador del Estado de Flujos de Efectivo (voluntario en Pymes) y una previsión de tesorería a 13 semanas a partir de las facturas pendientes y las recurrencias. Diseñado como herramienta de apoyo para la dirección financiera.
author: Isaac Romà
author_url: https://isaacroma.com
version: 0.1.0
license: MIT
requires: asientos-contables
---

# Mod: Cash flow

> **Diseño. Aún no funciona.** Este documento describe lo que se quiere construir. No hay código: no lo instales ni esperes ninguno de los resultados descritos.

## Qué añadiría al núcleo

### 1. Estado de Flujos de Efectivo (EFE)

El EFE **no es obligatorio en el PGC de Pymes: es voluntario en Pymes** (sí lo es en el modelo normal). Este mod prepararía un borrador para quien quiera presentarlo o usarlo internamente. Clasificaría los movimientos en:

- **Explotación**: cobros de clientes, pagos a proveedores, impuestos, personal.
- **Inversión**: compra y venta de inmovilizado.
- **Financiación**: préstamos, aportaciones, dividendos.

Salida prevista: `EFE_AAAA.xlsx` (borrador para revisar con el asesor).

### 2. Previsión a 13 semanas

Basada en facturas emitidas pendientes de cobro, recibidas pendientes de pago (el núcleo ya guarda los pendientes en `pendientes.json`), recurrencias detectadas (nóminas, alquileres, seguros), impuestos previstos según el calendario de la AEAT y vencimientos de préstamos y leasing.

Salida prevista: `prevision_tesoreria_13s.xlsx` con la previsión semana a semana, alertas de tensión y los supuestos usados (editables).

### 3. Alertas previstas

- Saldo proyectado negativo.
- Caída fuerte respecto a la semana anterior.
- Un cliente concentra una parte muy alta de los cobros.
- Punto muerto de tesorería.

## Ejemplo de informe previsto

```
RESUMEN SEMANA 43

Caja de arranque:   142.000 €
Cobros previstos:    85.000 €
Pagos previstos:    110.000 €
Caja de cierre:     117.000 €

ALERTA: saldo proyectado de -8.000 € a final de semana
Causa: pago fraccionado del Impuesto sobre Sociedades (modelo 202, hasta el 20 de octubre) junto con las nóminas
Acción: adelantar el cobro de un cliente o hablar con el banco
```

Los pagos fraccionados del Impuesto sobre Sociedades (modelo 202) se hacen en **abril, octubre y diciembre**.

## Parámetros previstos: `parametros_cashflow.xlsx`

Plazo medio de cobro y de pago, saldo de apertura por banco, línea de crédito disponible y umbral mínimo de caja operativa.

## Fuera de alcance

Grupos consolidados, multidivisa, cash pooling y sistemas de gestión de tesorería: consultar con el asesor.

---

**Autor:** Isaac Romà · **Licencia:** MIT
