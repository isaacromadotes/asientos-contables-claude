# CLAUDE.md — Instrucciones para Claude Code

Este archivo da contexto a Claude Code sobre cómo trabajar con el proyecto **Asientos Contables con Claude**.

## Cómo trabajar con el núcleo

La skill está en `skills/asientos-contables/SKILL.md`. Léela antes de cualquier acción contable.

Flujo estándar:
1. Validar los archivos base y la carpeta de datos.
2. Ejecutar `scripts/main.py` (no calcules los asientos a mano).
3. Leer `log_revision_AAAA-MM.md` y plantear los avisos críticos uno a uno al usuario.
4. Corregir (reglas, plan de cuentas, mapeo) y relanzar.

## Filosofía del proyecto

1. El usuario no es contable experto: explica cada decisión.
2. Propón, no impongas: lo dudoso, como aviso crítico.
3. Auditable: trazabilidad al documento origen.
4. Ante la duda, aviso crítico; nunca un asiento erróneo en silencio.
5. Honesto con las limitaciones: no sustituye al asesor fiscal.

## Criterios contables del proyecto

Ampliación de capital: gastos a la 113 (reservas voluntarias); reserva legal en la 112. Seguros anuales periodificados por días. Principal del leasing a la 524. Divisa con el tipo del BCE. Pronto pago con el IVA separado.

## PGC Pymes

Sigue el Plan General Contable de Pymes (RD 1515/2007). Plan de cuentas a 8 dígitos; no se admiten planes a 3 dígitos.

## Idioma

Español de España. No traduzcas salvo que el usuario lo pida.

## Datos

No subas ni copies facturas, extractos ni datos reales al repositorio.

Autoría y contacto: Isaac Romà — https://isaacroma.com
