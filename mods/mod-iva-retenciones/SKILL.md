---
name: mod-iva-retenciones
description: Diseño (sin código, aún no funciona) de un mod opcional que añadiría al núcleo el desglose de IVA español (soportado deducible y no deducible, repercutido, ISP, intracomunitario) y los libros de IVA para preparar el modelo 303. Diseñado para revisión del asesor.
author: Isaac Romà
author_url: https://isaacroma.com
version: 0.1.0
license: MIT
requires: asientos-contables
---

# Mod: IVA y retenciones

> **Diseño. Aún no funciona.** Este documento describe lo que se quiere construir. No hay código: no lo instales ni esperes ninguno de los resultados descritos. El núcleo (`asientos-contables`) ya trata el IVA por tipo, las retenciones, el recargo de equivalencia, la ISP y las operaciones intracomunitarias.

## Qué añadiría al núcleo

### IVA soportado (gastos)
- **472** IVA soportado deducible, por tipo (21 %, 10 %, 4 %).
- IVA soportado en adquisiciones intracomunitarias y con inversión del sujeto pasivo (autorrepercutido).
- IVA soportado en importaciones.

**IVA no deducible: no va a la 472.** Cuando una parte del IVA no se puede deducir (por ejemplo, un ticket sin NIF o un gasto no afecto), esa cuota es **mayor coste** del gasto o del activo adquirido: se suma al importe de la cuenta de gasto (6xx) o de inmovilizado (2xx) correspondiente. Solo la parte deducible se lleva a la 472.

### IVA repercutido (ingresos)
- **477** IVA repercutido en régimen general, por tipo.
- IVA repercutido autorrepercutido (intracomunitario e ISP).
- Recargo de equivalencia repercutido (una 477 propia).

### Retenciones
- **4751** HP acreedora por retenciones practicadas (profesionales, alquileres).
- **473** HP retenciones y pagos a cuenta (las que nos practican nuestros clientes).

## Reglas previstas

- **Deducible**: compras y gastos afectos.
- **No deducible o dudoso** (regalos, atenciones personales, turismos, comidas de trabajo, viajes mixtos): preguntar.
- Retenciones: respetar la que ya viene desglosada en la factura; si no viene, preguntar el porcentaje (profesionales y alquileres no tienen un porcentaje único).
- Intracomunitarias y servicios de fuera de la UE: autorrepercusión con asiento compensatorio y aviso para confirmar el tipo.

## Salidas previstas

- `libro_iva_soportado_AAAA-TX.xlsx`
- `libro_iva_repercutido_AAAA-TX.xlsx`
- `resumen_modelo_303_AAAA-TX.xlsx`

El resumen del 303 sería un borrador para el asesor, nunca una presentación oficial.

## Fuera de alcance

Prorrata, criterio de caja, REBU, grupo de IVA, operaciones triangulares, Canarias, Ceuta y Melilla (IGIC/IPSI): consultar con el asesor.

---

**Autor:** Isaac Romà · **Licencia:** MIT
