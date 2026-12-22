# Preguntas frecuentes (FAQ)

## ¿Es gratis?
Sí, licencia MIT. Si lo usas con Claude, pagas lo que cueste tu plan de Claude.

## ¿Sustituye a mi asesor fiscal?
No. Es una herramienta de preparación: propone asientos y señala lo dudoso. Tu asesor debe revisarlos.

## ¿Es legal para la AEAT?
No está certificado. Ayuda a preparar asientos; tu asesor debe revisarlos. Conserva siempre las facturas originales y la trazabilidad que genera el sistema.

## ¿Funciona con PGC Normal?
La base es el PGC de Pymes. El PGC Normal comparte buena parte de las cuentas, pero no se ha probado.

## ¿Qué sectores cubre?
Es genérico. Sectores con adaptaciones propias del PGC (construcción, inmobiliario, agrario, hostelería...) no están contemplados.

## ¿Puedo importar el diario en A3, ContaSOL, Sage o Holded?
El diario es un Excel con columnas estándar (fecha, nº de asiento, cuenta, debe, haber, concepto, documento, hash). **No se ha probado la importación en ningún programa**: probablemente tendrás que adaptar las columnas al formato de importación del tuyo.

## ¿Qué pasa con mis datos?
Los scripts se ejecutan en tu ordenador. Lo que Claude lea para ayudarte a revisarlo se procesa en los servidores de Anthropic durante la sesión y se conserva según tu plan y configuración: normalmente 30 días, y hasta 5 años en planes Free/Pro/Max si permites su uso para mejorar los modelos ([política de datos](https://code.claude.com/docs/en/data-usage)).

## ¿Qué formatos lee?
Facturas en PDF (con texto, o escaneadas si instalas Tesseract con español) y extractos en CSV. Si una factura no se lee, queda como aviso crítico y puedes pasarla a `facturas_manual.csv`.

## ¿Dónde reporto errores?
En GitHub Issues. No adjuntes facturas ni datos reales: descríbelo con datos inventados.
