"""Paso 1: comprueba que están los ficheros base y las carpetas."""
from pathlib import Path

BASE = ("plan_cuentas.xlsx", "mapeo_bancos.xlsx", "sumas_saldos.xlsx")


def localizar(ruta):
    """Acepta la carpeta de datos o una que la contenga (ZIP descomprimido con carpeta propia)."""
    ruta = Path(ruta)
    for c in [ruta, *sorted(p for p in ruta.glob("*") if p.is_dir())]:
        if (c / BASE[0]).exists():
            return c
    raise SystemExit(f"No encuentro {BASE[0]} en {ruta}")


def validar(datos):
    faltan = [b for b in BASE if not (datos / b).exists()]
    if faltan:
        raise SystemExit("Faltan ficheros base: " + ", ".join(faltan))
    n = {c: len([p for p in (datos / c).glob("*") if p.suffix.lower() in ext])
         for c, ext in (("gastos", {".pdf"}), ("ingresos", {".pdf"}), ("extractos", {".csv", ".pdf"}))}
    if not sum(n.values()):
        raise SystemExit("No hay facturas ni extractos que procesar.")
    return n
