---
name: asientos-contables
description: Núcleo del sistema de asientos contables PGC Pymes español a partir de facturas en PDF, extractos bancarios en CSV y el plan de cuentas del usuario. Ejecuta los scripts de la skill, que generan un diario contable en Excel, un log de revisión y la trazabilidad de cada asiento. Modo asistido. Usa esta skill cuando el usuario quiera generar asientos contables, procesar facturas, pasar su contabilidad del mes o contabilizar en PGC español.
author: Isaac Romà
author_url: https://isaacroma.com
version: 0.1.0
license: MIT
---

# Skill: Asientos Contables (núcleo)

> **Autor:** Isaac Romà — https://isaacroma.com

## Qué hace

Genera asientos siguiendo el **Plan General Contable de Pymes español** (RD 1515/2007) con scripts de Python que comprueban la partida doble, a partir de:

- **Plan de cuentas del usuario** (`plan_cuentas.xlsx`)
- **Mapeo de conceptos bancarios y cuentas** (`mapeo_bancos.xlsx`)
- **Sumas y saldos de partida** (`sumas_saldos.xlsx`)
- **PDF de facturas de gastos** (`gastos/`) y de ingresos (`ingresos/`), un PDF por factura
- **Extractos bancarios en CSV** (`extractos/`). No se leen extractos en PDF ni en Excel

Salida (en `output/`):
- `asientos_AAAA-MM.xlsx`: diario (columnas estándar; la importación en programas contables no está probada)
- `log_revision_AAAA-MM.md`: avisos críticos e informativos para la revisión humana
- `trazabilidad_AAAA-MM.xlsx`: cada asiento con su documento origen
- `registro_hashes.json` y `pendientes.json`: memoria entre ejecuciones. **No los borres.**

---

## Cómo ejecutarlo: usa siempre los scripts

> En desarrollo (versión 0.1). Hay tests automáticos con facturas ficticias. Revisa el resultado antes de contabilizar.

No calcules los asientos a mano: los scripts de `scripts/` (junto a este archivo) aplican el flujo y validan la partida doble.

**1. Preparación (una vez)**

```bash
python -m pip install -r scripts/requirements.txt
```

Para facturas escaneadas hace falta Tesseract con español (`spa.traineddata`, en la instalación o en `~/tessdata`). Sin él, esas facturas no se contabilizan y salen como aviso crítico.

**2. Generar los asientos**

```bash
python scripts/main.py CARPETA_DATOS --salida CARPETA_DATOS/output --cierre AAAA-MM-DD
```

En Windows, `python` y barras invertidas; en Mac y Linux, `python3`.

`CARPETA_DATOS` contiene los 3 Excel base y las carpetas `gastos/`, `ingresos/` y `extractos/`. Además, opcionalmente:

- `empresa.json` con `{"nif": "..."}`: el NIF de la empresa del usuario. Permite saber quién es el proveedor o el cliente en facturas sin «Emisor/Receptor». Sin él, esos diseños no se leen (también vale `--nif`).
- `facturas_manual.csv` (o `facturas_manual.xlsx`): vía alternativa (ver abajo).
- `cuentas_bancos.csv` (`patron;cuenta`): para elegir la cuenta 572 por IBAN o por nombre cuando hay dos cuentas del mismo banco.
- `tipos_cambio.csv` (`Fecha;Moneda;Unidades por euro`, tipos oficiales del BCE) si hay facturas en divisa. Sin el tipo de esa fecha, la factura no se contabiliza.

Pasa siempre `--cierre` si el usuario ha dicho el mes: lo posterior a esa fecha queda fuera (con aviso) y entrará al cerrar su mes. Sin `--cierre`, se usa el fin del último mes con documentos.

**3. Revisar con el usuario**

1. Lee `log_revision_AAAA-MM.md` completo.
2. Plantea los **avisos críticos** uno a uno, explicando el motivo y tu propuesta. No los des por resueltos.
3. Resume los informativos y la línea de bancos. Si pone DIFERENCIA, dilo.
4. Las líneas en rojo del diario requieren revisión.

**4. Corregir y relanzar**

- Cuenta mal asignada: ajusta `scripts/reglas_clasificacion.json`.
- Movimiento bancario sin regla: añádela en `mapeo_bancos.xlsx`.
- Cuenta que falta (proveedor, cliente, IVA de un tipo...): añádela en `plan_cuentas.xlsx`, con permiso del usuario.
- Relanzar el mismo mes lo regenera entero, sin duplicar. No edites el diario a mano: el siguiente lanzamiento lo sobrescribe.

### Vía alternativa: `facturas_manual.csv`

Si una factura sale como `NO_PROCESADA` o `NO_LEIDO` y **tú la puedes leer**, no la inventes ni la contabilices a mano:

1. Abre el PDF y rellena una fila en `facturas_manual.csv` (modelo en `plantillas/facturas_manual.csv`): tipo, fichero, número, fecha, tercero, NIF, concepto, base, tipo y cuota de IVA, retención, recargo, total, etc. Una fila por tipo de IVA.
2. Enseña al usuario lo que has escrito, junto a los datos del documento, y pídele que lo confirme.
3. Solo cuando confirme, escribe `sí` en la columna `confirmada` y relanza. El motor contabiliza únicamente las filas confirmadas, con las mismas reglas y avisos que las facturas en PDF.

Si el usuario lo abre en Excel y lo guarda como `facturas_manual.xlsx`, también se lee. Deja solo uno: con los dos rellenos se usa el Excel y sale un aviso crítico.

### Validar contra un dataset de prueba (opcional)

```bash
python scripts/validar_resultado.py CARPETA_DATOS CARPETA_SALIDA --minimo 20
```

Necesita `referencia/resultado_esperado.xlsx` y `referencia/comprobaciones.json` en el dataset.

---

## Flujo de trabajo que aplican los scripts

1. **Validar entradas**: los 3 archivos base, las carpetas y `empresa.json`. Avisa de **cada archivo que no se puede leer** (Excel, fotos, subcarpetas, extractos en PDF).
2. **Facturas de gastos e ingresos**: extraen fecha de factura (nunca un vencimiento), emisor y receptor (con el NIF de la empresa), base, IVA por tipo, retención, recargo, total y concepto. Un PDF con varias facturas no se contabiliza.
3. **Clasificación**: cuenta de gasto o ingreso por reglas; proveedor o cliente; IVA por tipo. Sin cuenta propia se usa la genérica (aviso crítico); sin genérica, la factura se aparta.
4. **Extractos**: cada movimiento por `mapeo_bancos.xlsx`; cuenta 572 por configuración, IBAN o nombre del archivo.
5. **Conciliación** (primera versión): un pago o cobro cancela su factura; los pendientes se guardan en `pendientes.json` para el mes siguiente.
6. **Diario y log**: orden cronológico, partida doble comprobada.

### Qué hace el motor con los casos especiales

- Venta con retención: 473 al debe. Venta con recargo de equivalencia: haber en una 477. Abonos con retención.
- Rectificativa: siempre se trata como abono. Si venía con importes en positivo, aviso crítico.
- Inversión del sujeto pasivo (proveedor español): autorrepercute 472 y 477 al 21 % por defecto, con aviso crítico para confirmar el tipo.
- Proveedor de fuera de la UE: servicio (software, cloud, publicidad...) autorrepercute el IVA, sin DUA; bien, aviso del DUA; si el concepto no lo aclara, el aviso `IMPORTACION` lo plantea: **pregunta al usuario** si es un servicio o un bien.
- Abono de un proveedor de la UE, o de un servicio de fuera de la UE: revierte también el IVA autorrepercutido (472 y 477), con aviso crítico.
- Cuentas genéricas: un solo aviso `CUENTA_GENERICA` por ejecución, con los proveedores o clientes y sus facturas.
- Saldo de los bancos: el de cierre pasa al mes siguiente (`pendientes.json`). Si `sumas_saldos.xlsx` se ha actualizado, manda el archivo.
- Un documento cuyo asiento no cuadra se aparta con aviso crítico y el lote sigue.

---

## Reglas clave

1. **Idempotencia**: hash de cada factura y movimiento.
2. **PGC Pymes**, cuentas a 8 dígitos. No se admiten planes a 3 dígitos.
3. **Partida doble**: se valida antes de escribir.
4. **Fechas**: la fecha de la factura, no la de subida.
5. **Divisa**: euros por defecto; en divisa, con el tipo del BCE.
6. **Nunca inventar cuentas**: solo las del plan.
7. **Ante la duda, aviso crítico.** Nunca un asiento erróneo en silencio.

Criterios contables: ampliación de capital a la 113; seguros anuales por días; principal del leasing a la 524; pronto pago con el IVA separado; reserva legal en la 112 y voluntarias en la 113.

---

## Mods

Los mods de `mods/` (`mod-iva-retenciones`, `mod-amortizaciones`, `mod-cashflow`) son documentos de diseño sin código: **aún no funcionan**. No los actives ni prometas sus resultados.

---

## Limitaciones

Esta skill **no**:
- Presenta impuestos ante la AEAT ni está certificada.
- Sustituye al asesor fiscal o contable.
- Firma cuentas anuales.
- Importa directamente en programas contables (la importación no está probada).
- Lee extractos en PDF ni en Excel (expórtalos a CSV).
- Registra nóminas completas: solo el neto que aparece en el banco.
- NO está probada de extremo a extremo dentro de Claude Code: los scripts tienen tests automáticos, pero el uso de la skill por parte de Claude no.

**Autor:** Isaac Romà — https://isaacroma.com · **Licencia:** MIT
