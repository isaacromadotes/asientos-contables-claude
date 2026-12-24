"""Paso 1: comprueba que están los ficheros base y las carpetas, y lee la configuración de la empresa."""
import json
from pathlib import Path

from comun import ignorable
from leer_facturas import ficheros_manual

BASE = ("plan_cuentas.xlsx", "mapeo_bancos.xlsx", "sumas_saldos.xlsx")


def localizar(ruta):
    """Acepta la carpeta de datos o una que la contenga (ZIP descomprimido con carpeta propia)."""
    ruta = Path(ruta)
    for c in [ruta, *sorted(p for p in ruta.glob("*") if p.is_dir())]:
        if (c / BASE[0]).exists():
            return c
    raise SystemExit(f"No encuentro {BASE[0]} en {ruta}")


def leer_empresa(datos):
    """empresa.json: {"nif": "B12345674", "nombre": "..."}. El NIF permite distinguir a la empresa de su proveedor o cliente."""
    ruta = Path(datos) / "empresa.json"
    if not ruta.exists():
        return {}
    try:
        return json.loads(ruta.read_text("utf-8-sig"))
    except ValueError as e:
        raise SystemExit(f"empresa.json no es un JSON válido ({e}). Ejemplo: {{\"nif\": \"B12345674\"}}") from None


def validar(datos):
    faltan = [b for b in BASE if not (datos / b).exists()]
    if faltan:
        raise SystemExit("Faltan ficheros base: " + ", ".join(faltan))
    n = {c: len([p for p in (datos / c).glob("*") if p.suffix.lower() in ext and not ignorable(p)])
         for c, ext in (("gastos", {".pdf"}), ("ingresos", {".pdf"}), ("extractos", {".csv", ".pdf"}))}
    hay_manual = bool(ficheros_manual(datos))
    if not sum(n.values()) and not hay_manual:
        otros = [f"{c}/{p.name}" for c in n for p in (datos / c).glob("*") if not ignorable(p)]
        raise SystemExit("No hay facturas (PDF) ni extractos (CSV) que procesar."
                         + (" Archivos que no se leen: " + ", ".join(otros) + "." if otros else ""))
    return n
