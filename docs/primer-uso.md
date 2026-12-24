# Guía de primer uso

## Qué preparar

- [ ] `plan_cuentas.xlsx` con tu cuadro real. Debe incluir las cuentas de IVA por tipo (472/477 al 21%, 10% y 4%), las de ISP e intracomunitario, la 473 (retenciones que nos hacen), la 4751 (retenciones que practicas), 480, 524, 608, 708 y las cuentas genéricas «Proveedores generales» y «Clientes generales». Mira `plantillas/plan_cuentas.xlsx`.
- [ ] `mapeo_bancos.xlsx` con 10-20 reglas iniciales. Todas sus cuentas deben existir en el plan.
- [ ] `sumas_saldos.xlsx` con el saldo exacto a la fecha de inicio (debe = haber).
- [ ] `empresa.json` con el NIF de tu empresa (`{"nif": "B12345674"}`). Sin él, solo se leen las facturas con «Emisor» y «Receptor» etiquetados.
- [ ] Carpetas `gastos/` e `ingresos/` con un **PDF por factura**, y `extractos/` con CSV.

## Cómo nombrar los extractos

El nombre del archivo CSV debe permitir saber de qué cuenta bancaria es: tiene que contener una palabra de la descripción de la cuenta 572 del plan. Con una cuenta «Banco Santander c/c», sirve `santander_octubre.csv`.

Si tienes **dos cuentas del mismo banco** («Banco Santander c/c» y «Banco Santander c/c nóminas»), el motor no adivina: nombra los archivos con algo que las distinga (`santander_nominas_octubre.csv`), pon el IBAN en el nombre o en las primeras líneas del archivo si el IBAN figura en la descripción de la cuenta, o crea `cuentas_bancos.csv` (modelo en `plantillas/`) con `patrón;cuenta`. Si hay dudas, avisa con `BANCO_AMBIGUO` y no lee el archivo.

Formatos de extracto admitidos: columna `Importe`, o columnas `Cargo` y `Abono` (`Debe` y `Haber`); con o sin columna de saldo; ordenados del más antiguo al más nuevo o al revés.

## Flujo

1. Abre Claude Code en la carpeta de tu empresa.
2. Pide: *«Genera los asientos contables de [mes]»*. Indica el mes: así se usa `--cierre`, que deja fuera lo posterior a esa fecha.
3. Revisa `log_revision_AAAA-MM.md`. Los **avisos críticos** se resuelven uno a uno.
4. Revisa `asientos_AAAA-MM.xlsx` (en rojo, lo que requiere revisión) y `trazabilidad_AAAA-MM.xlsx`.
5. Lleva el diario a tu software contable adaptando las columnas (la importación no está probada).

## Si una factura no se lee

El aviso `NO_PROCESADA` indica el motivo. Si el PDF es legible para una persona, pide a Claude que rellene `facturas_manual.csv` (modelo en `plantillas/`), **comprueba cada fila contra el original** y escribe «sí» en la columna `confirmada`. Solo las filas confirmadas se contabilizan. Puedes guardarlo como CSV o como Excel (`facturas_manual.xlsx`), pero deja solo uno de los dos.

Un PDF con varias facturas no se contabiliza (`VARIAS_FACTURAS`): sepáralas en un PDF por factura.

## Errores típicos del primer mes

### «Me faltan cuentas»
Si un proveedor o cliente no tiene cuenta propia, se usa la genérica, con un solo aviso crítico `CUENTA_GENERICA` que lista proveedores y facturas; si no hay genérica (o falta la cuenta del tipo de IVA), la factura se aparta con un aviso que pide el alta. Añade la cuenta en `plan_cuentas.xlsx` y relanza.

### «Un movimiento del banco queda sin contabilizar»
Añade la regla en `mapeo_bancos.xlsx`. Una expresión regular mal escrita detiene el proceso con un mensaje que indica la fila.

### «Facturas duplicadas»
Se detectan por el archivo y por emisor + número + importe. Revisa el log.

### «El saldo no cuadra»
Es la señal más importante. No pases al mes siguiente hasta que cuadre.

## El mes siguiente

1. Deja en `gastos/`, `ingresos/` y `extractos/` solo los documentos del mes nuevo (o todos: lo ya contabilizado se omite con un aviso).
2. Lanza el mes con su `--cierre`. Las facturas que quedaron pendientes de cobro o pago se recuperan solas de `output/pendientes.json`, así el pago de una factura de octubre se concilia en noviembre. No hace falta repetirlas en `sumas_saldos.xlsx`; si las incluyes, se cuentan una sola vez.
3. El saldo de cada banco también se arrastra: el mes siguiente parte del saldo contable con el que cerró el anterior, sin que tengas que tocar `sumas_saldos.xlsx`. Si actualizas `sumas_saldos.xlsx`, se usa el del archivo (no se suma dos veces); si no coincide con el cierre anterior, avisa con `SALDO_BANCO_DIFIERE`.
4. No borres `output/registro_hashes.json` ni `output/pendientes.json`, y usa la misma carpeta de salida todos los meses: ahí se guardan los pendientes y los saldos. Si el mes anterior se cerró con una versión que no guardaba saldos, vuelve a lanzarlo antes (o actualiza `sumas_saldos.xlsx`).
