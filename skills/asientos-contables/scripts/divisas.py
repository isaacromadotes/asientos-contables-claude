"""Pasa a euros las facturas en divisa con los tipos de tipos_cambio.csv (unidades de divisa por euro, como el BCE)."""
import csv
from datetime import timedelta
from decimal import Decimal
from pathlib import Path

from comun import fecha, redondea

DIAS_VALIDEZ = 5  # fines de semana y festivos: vale el último tipo publicado
DESVIO_MAXIMO = 5  # % respecto al tipo oficial a partir del cual la diferencia no parece cambio


class Cambios:
    def __init__(self, ruta):
        self.tipos = {}
        if Path(ruta).exists():
            for f in list(csv.reader(Path(ruta).read_text("utf-8-sig").splitlines(), delimiter=";"))[1:]:
                if len(f) >= 3 and fecha(f[0]):
                    self.tipos[f[1].strip().upper(), fecha(f[0])] = Decimal(f[2].strip().replace(",", "."))

    def tipo(self, moneda, dia):
        return next((t for d in range(DIAS_VALIDEZ + 1) if (t := self.tipos.get((moneda, dia - timedelta(days=d))))), None)

    def a_euros(self, f):
        """Convierte la factura en el sitio. Sin tipo oficial no se inventa: ValueError."""
        if f.moneda == "EUR":
            return
        t = self.tipo(f.moneda, f.fecha)
        if not t:
            raise ValueError(f"factura en {f.moneda} y falta el tipo de cambio del {f.fecha:%d/%m/%Y} en tipos_cambio.csv")
        cuadraba = f.total == f.total_doc
        f.tasa, f.total_divisa = t, f.total
        for campo in ("base", "retencion", "recargo", "suplidos", "total_doc"):
            setattr(f, campo, redondea(getattr(f, campo) / t))
        f.ivas = [(p, redondea(b / t), redondea(c / t)) for p, b, c in f.ivas]
        f.total = f.base + sum(c for *_, c in f.ivas) + f.recargo + f.suplidos - f.retencion
        if cuadraba:
            f.total_doc = f.total
