"""Partidas pendientes de cobro o pago que pasan de un mes al siguiente (pendientes.json).

Al cerrar un mes se guarda lo que sigue sin cobrar o pagar; el mes siguiente lo recupera para poder
conciliar el pago de una factura que no está en sus carpetas. Relanzar un mes sustituye solo su entrada.
"""
import json
from decimal import Decimal
from pathlib import Path

from conciliar import Partida


def _a_dict(p):
    return {"numero": p.numero, "tercero": p.tercero, "tipo": p.tipo, "cuenta": p.cuenta, "total": str(p.total), "pendiente": str(p.pendiente),
            "moneda": p.moneda, "total_divisa": None if p.total_divisa is None else str(p.total_divisa),
            "ivas": [[c, str(x)] for c, x in p.ivas], "texto": p.texto}


def _partida(d):
    return Partida(d["numero"], d["tercero"], d["tipo"], d["cuenta"], Decimal(d["total"]), Decimal(d["pendiente"]), d["moneda"],
                   None if d["total_divisa"] is None else Decimal(d["total_divisa"]), [(c, Decimal(x)) for c, x in d["ivas"]], d["texto"],
                   arrastrada=True)


class Pendientes:
    def __init__(self, ruta, periodo):
        self.ruta, self.periodo = Path(ruta), periodo
        try:
            self.datos = json.loads(self.ruta.read_text("utf-8")) if self.ruta.exists() else {}
        except (ValueError, OSError) as e:
            raise SystemExit(f"{self.ruta.name} está dañado ({e}). Bórralo o corrígelo: sin él no se pueden arrastrar los pendientes del mes anterior.") from None

    def cargar(self):
        """Lo que quedó pendiente al cerrar el último período anterior al actual."""
        previos = [k for k in self.datos if k < self.periodo]
        return [_partida(d) for d in self.datos[max(previos)]] if previos else []

    def guarda(self, partidas):
        self.datos[self.periodo] = [_a_dict(p) for p in partidas]
        self.ruta.write_text(json.dumps(self.datos, indent=1, sort_keys=True, ensure_ascii=False), "utf-8")
