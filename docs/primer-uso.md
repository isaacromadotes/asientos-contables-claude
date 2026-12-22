# Guía de primer uso

> **Autor:** Isaac Romà — https://isaacroma.com

## El primer mes es el más importante

El sistema aprende tus proveedores, clientes, conceptos bancarios, criterios y particularidades. Dedícale tiempo. A partir del segundo mes fluye solo.

## Checklist

- [ ] `plan_cuentas.xlsx` con tu cuadro real
- [ ] `mapeo_bancos.xlsx` con 10-20 reglas iniciales
- [ ] `sumas_saldos.xlsx` con saldo exacto a fecha de inicio
- [ ] Carpetas `/gastos/`, `/ingresos/`, `/extractos/`
- [ ] Nombres de PDFs descriptivos

## Flujo

1. Arranca Claude Code en la carpeta del proyecto
2. Pide: *"Genera los asientos contables de [mes]"*
3. Confirma el alcance
4. Responde cada pregunta con criterio
5. Revisa `asientos_YYYY-MM.xlsx`, `log_revision_YYYY-MM.md` y `trazabilidad_YYYY-MM.xlsx`
6. Importa al software contable

## Errores típicos del primer mes

### "Me faltan cuentas"
Añádelas en `plan_cuentas.xlsx` y relanza.

### "No reconoce el formato de mi banco"
Añade regla en `mapeo_bancos.xlsx`. Para bancos complejos, [Isaac Romà](https://isaacroma.com) tiene conectores hechos.

### "Facturas duplicadas"
El hash detecta duplicados exactos. Revisa el log.

### "Saldo no cuadra"
Señal más importante. NO pases al mes siguiente hasta cuadrar. Si no puedes, [Isaac Romà](https://isaacroma.com) ofrece "primer cierre asistido".

## Después del primer mes

A partir del mes 2:
1. Vacía carpetas anteriores
2. Mete PDFs y extractos nuevos
3. "Contabiliza [mes]"
4. Revisa log (casi vacío)
5. Importa

Tiempo medio desde mes 3: **30-60 minutos**.

---

**Autor:** Isaac Romà — https://isaacroma.com
