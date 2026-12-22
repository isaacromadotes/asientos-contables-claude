# Guía de instalación

## Requisitos

- **Python 3.12** (la versión probada; otras 3.x recientes deberían servir) y `git`.
- [Claude Code](https://code.claude.com), si quieres que Claude lance los scripts y te ayude a revisar los avisos. Los scripts también funcionan sin Claude.
- Tus facturas en **PDF**, tus extractos bancarios en **CSV** (solo CSV: los extractos en PDF o Excel no se leen) y tu plan de cuentas en Excel.
- Tesseract con español, **solo si tienes facturas escaneadas**.

Comprueba Python: `python3 --version` (Mac/Linux) o `python --version` (Windows).

## 1. Descarga e instala las dependencias

**Mac / Linux**

```bash
git clone https://github.com/isaacromadotes/asientos-contables-claude.git
cd asientos-contables-claude
python3 -m pip install -r skills/asientos-contables/scripts/requirements.txt
```

**Windows (PowerShell)**

```powershell
git clone https://github.com/isaacromadotes/asientos-contables-claude.git
cd asientos-contables-claude
python -m pip install -r skills\asientos-contables\scripts\requirements.txt
```

## 2. Instala la skill en Claude Code

**Mac / Linux**

```bash
mkdir -p ~/.claude/skills
cp -r skills/asientos-contables ~/.claude/skills/
```

**Windows (PowerShell)**

```powershell
New-Item -ItemType Directory -Force "$HOME\.claude\skills" | Out-Null
Copy-Item -Recurse skills\asientos-contables "$HOME\.claude\skills\"
```

El `mkdir -p` (o `New-Item`) es necesario si es la primera vez que usas skills: sin esa carpeta, el comando de copia falla.

Los mods de la carpeta `mods/` son solo documentos de diseño, todavía no funcionan: no los instales.

## 3. Tesseract (solo para facturas escaneadas)

Instálalo **con el idioma español**.

- Windows: instalador de [UB Mannheim](https://github.com/UB-Mannheim/tesseract/wiki), marcando «Spanish». Si no tienes permisos de administrador, copia `spa.traineddata` en `%USERPROFILE%\tessdata`.
- macOS: `brew install tesseract tesseract-lang`
- Linux (Debian/Ubuntu): `sudo apt install tesseract-ocr tesseract-ocr-spa`

Sin Tesseract, las facturas escaneadas no se contabilizan y salen como aviso crítico.

## 4. Prepara la carpeta de tu empresa

Fuera del repositorio. Nunca subas facturas ni datos reales a GitHub.

**Mac / Linux**

```bash
mkdir -p ~/contabilidad-miempresa-2026/{gastos,ingresos,extractos}
cp plantillas/plan_cuentas.xlsx plantillas/mapeo_bancos.xlsx plantillas/sumas_saldos.xlsx plantillas/empresa.json ~/contabilidad-miempresa-2026/
```

**Windows (PowerShell)**

```powershell
$d = "$HOME\contabilidad-miempresa-2026"
New-Item -ItemType Directory -Force "$d\gastos", "$d\ingresos", "$d\extractos" | Out-Null
Copy-Item plantillas\plan_cuentas.xlsx, plantillas\mapeo_bancos.xlsx, plantillas\sumas_saldos.xlsx, plantillas\empresa.json $d
```

Rellena las tres plantillas y pon en `empresa.json` el NIF de tu empresa. Después abre Claude Code en esa carpeta (`claude`) o ejecuta tú mismo:

```bash
python3 ruta/al/repo/skills/asientos-contables/scripts/main.py . --cierre 2026-10-31
```

(En Windows, `python` y barras invertidas.)

## 5. Comprueba que funciona

Con la empresa ficticia del repo:

```bash
python3 skills/asientos-contables/scripts/main.py ejemplos/empresa-ficticia --salida ejemplos/empresa-ficticia/output --cierre 2026-10-31
```

Con la empresa ficticia debe terminar con la línea `11 asientos · 1 avisos críticos · ejemplos\empresa-ficticia\output` (el aviso es `MULTIPLE_IVA` de la factura D-0457) y crear `ejemplos/empresa-ficticia/output/log_revision_2026-10.md`.

**Windows:** en la consola clásica el símbolo «·» puede verse como «�». Usa Windows Terminal o ejecuta antes `chcp 65001`; es solo de visualización y el resultado es el mismo.

## Soporte

Dudas y errores: GitHub Issues (sin adjuntar facturas ni datos reales).
