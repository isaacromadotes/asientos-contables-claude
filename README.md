# Asientos Contables con Claude

Genera un diario contable en Excel (PGC Pymes español) a partir de facturas en PDF, extractos bancarios en CSV y tu plan de cuentas. Los asientos se calculan con scripts de Python que comprueban la partida doble; Claude Code los lanza y te ayuda a revisar los avisos.

[![Licencia MIT](https://img.shields.io/badge/licencia-MIT-blue.svg)](LICENSE)

> **Proyecto en desarrollo (versión 0.1).** Los scripts son una primera versión probada con facturas ficticias (hay tests automáticos en Windows y Linux). No está certificado ni sustituye a tu asesor: revisa siempre el resultado antes de contabilizar.

## Qué hace

- Lee facturas de gastos e ingresos en PDF (con texto, o escaneadas si instalas Tesseract) y extractos bancarios en CSV.
- Genera `asientos_AAAA-MM.xlsx` (el diario), `trazabilidad_AAAA-MM.xlsx` (de qué documento sale cada asiento) y `log_revision_AAAA-MM.md` (los avisos que debe revisar una persona).
- Usa solo las cuentas de tu plan. Si algo no está claro, **no inventa**: lo marca como aviso crítico o aparta ese documento.
- Distingue retenciones, recargo de equivalencia, abonos, inversión del sujeto pasivo, operaciones intracomunitarias y de fuera de la UE, facturas en divisa (con tipo del BCE), anticipos, leasing y periodificación de seguros por días.
- **Conciliación bancaria** (cruza cada pago o cobro con su factura) y **control de duplicados** (un archivo o una factura no se contabiliza dos veces): primera versión funcional. Los pendientes de cobro y pago pasan de un mes al siguiente.
- Si el motor no consigue leer una factura, Claude puede pasarla a `facturas_manual.csv`; tú la confirmas y el motor la contabiliza.

## Lo que no hace

- No presenta impuestos ni genera modelos oficiales, y no firma cuentas anuales.
- No lee todos los diseños de factura. Las que no entiende las aparta con un aviso y puedes pasarlas a facturas_manual.csv.
- No lee extractos en PDF ni en Excel: solo CSV.
- No registra nóminas completas (solo el neto que aparece en el banco).
- No se ha probado la importación del diario en A3, ContaSOL, Sage ni Holded: el Excel tiene columnas estándar y habrá que adaptarlo.
- No se admiten planes a 3 dígitos: las retenciones y el IVA por tipo necesitan subcuentas.

## Instalación

Necesitas **Python 3.12** (la versión probada; otras 3.x recientes deberían servir), `git` y, para usarlo con Claude, [Claude Code](https://code.claude.com).

**Mac / Linux**

```bash
git clone https://github.com/isaacromadotes/asientos-contables-claude.git
cd asientos-contables-claude
python3 --version
python3 -m pip install -r skills/asientos-contables/scripts/requirements.txt
mkdir -p ~/.claude/skills
cp -r skills/asientos-contables ~/.claude/skills/
```

**Windows (PowerShell)**

```powershell
git clone https://github.com/isaacromadotes/asientos-contables-claude.git
cd asientos-contables-claude
python --version
python -m pip install -r skills\asientos-contables\scripts\requirements.txt
New-Item -ItemType Directory -Force "$HOME\.claude\skills" | Out-Null
Copy-Item -Recurse skills\asientos-contables "$HOME\.claude\skills\"
```

**Tesseract (solo para facturas escaneadas).** Las facturas en PDF con texto no lo necesitan. Para las escaneadas instala Tesseract **con el idioma español**:

- Windows: instalador de [UB Mannheim](https://github.com/UB-Mannheim/tesseract/wiki) marcando «Spanish», o copia `spa.traineddata` en `%USERPROFILE%\tessdata`.
- macOS: `brew install tesseract tesseract-lang`
- Linux (Debian/Ubuntu): `sudo apt install tesseract-ocr tesseract-ocr-spa`

Sin Tesseract, una factura escaneada no se contabiliza y queda como aviso crítico.

## Probarlo con la empresa ficticia

El repo trae una empresa inventada en `ejemplos/empresa-ficticia/` (6 facturas de diseños distintos y un extracto). Todo es ficticio.

```bash
python3 skills/asientos-contables/scripts/main.py ejemplos/empresa-ficticia --salida ejemplos/empresa-ficticia/output --cierre 2026-10-31
```

En Windows: `python skills\asientos-contables\scripts\main.py ejemplos\empresa-ficticia --salida ejemplos\empresa-ficticia\output --cierre 2026-10-31`. Abre después `output/log_revision_2026-10.md`.

La última línea debe ser: `11 asientos · 1 avisos críticos · ejemplos\empresa-ficticia\output` (el aviso crítico es `MULTIPLE_IVA` de la factura D-0457, que lleva dos tipos de IVA). En la consola clásica de Windows el símbolo «·» puede verse como «�»: usa Windows Terminal o ejecuta antes `chcp 65001`. Es solo de visualización.

## Usarlo con tus datos

1. Crea una carpeta **fuera del repositorio** para la empresa (nunca subas facturas ni datos reales).
2. Copia en ella las tres plantillas de `plantillas/` (`plan_cuentas.xlsx`, `mapeo_bancos.xlsx`, `sumas_saldos.xlsx`) y rellénalas con tus datos. Crea las carpetas `gastos/`, `ingresos/` y `extractos/`.
3. Copia `plantillas/empresa.json` y pon el NIF de tu empresa: sirve para saber quién es el proveedor o el cliente en facturas con diseños distintos.
4. Abre Claude Code en esa carpeta y pide: *«Genera los asientos contables de octubre»*. También puedes ejecutar `main.py` tú mismo, como arriba.
5. Revisa los avisos críticos del log uno a uno. Lo que sale en rojo en el diario requiere revisión.

Ficheros opcionales: `facturas_manual.csv` o `.xlsx` (facturas que el motor no lee), `cuentas_bancos.csv` (si tienes dos cuentas del mismo banco) y `tipos_cambio.csv` (si hay facturas en divisa). Hay un modelo de cada uno en `plantillas/`. Más detalle en [docs/primer-uso.md](docs/primer-uso.md).

## Mods (opcionales)

| Mod | Para qué sirve | Estado |
|-----|---------------|--------|
| `mod-iva-retenciones` | Libros de IVA y resumen para el modelo 303 | Diseño. Aún no funciona |
| `mod-amortizaciones` | Tabla de activos y asientos de amortización | Diseño. Aún no funciona |
| `mod-cashflow` | Flujo de efectivo (voluntario en Pymes) y previsión de tesorería | Diseño. Aún no funciona |

Los mods son documentos de diseño sin código; por eso no hay instrucciones para instalarlos. El núcleo ya trata IVA, retenciones e ISP.

## Privacidad

Los scripts se ejecutan en tu ordenador, pero lo que Claude lea para ayudarte a revisarlo se procesa en los servidores de Anthropic durante la sesión y se conserva según tu plan y configuración: normalmente 30 días, y hasta 5 años en planes Free/Pro/Max si permites su uso para mejorar los modelos ([política de datos](https://code.claude.com/docs/en/data-usage)). No subas facturas ni datos reales a este repositorio.

## Tests

```bash
python -m pip install -r requirements-dev.txt
python -m pytest
```

## Autoría y licencia

Autor y mantenedor: Isaac Romà ([isaacroma.com](https://isaacroma.com)). Licencia MIT, ver [LICENSE](LICENSE). Contribuciones: [CONTRIBUTING.md](CONTRIBUTING.md).
