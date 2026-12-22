"""Partidas pendientes de cobro o pago que pasan de un mes al siguiente (pendientes.json).

Al cerrar un mes se guarda lo que sigue sin cobrar o pagar; el mes siguiente lo recupera para poder
conciliar el pago de una factura que no está en sus carpetas. Relanzar un mes sustituye solo su entrada.

En «bancos» se guarda además, por mes y cuenta 572, el saldo de sumas_saldos.xlsx que se vio y el saldo contable al cierre.
"""
import json
from decimal import Decimal
from pathlib import Path

from comun import CERO, Aviso, euros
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
        previos = [k for k in self.datos if k != "bancos" and k < self.periodo]
        return [_partida(d) for d in self.datos[max(previos)]] if previos else []

    def apertura_bancos(self, apertura, avisos):
        """La apertura con el saldo de cada banco al cierre anterior.

        Si sumas_saldos.xlsx no ha cambiado desde entonces, vale el saldo arrastrado; si se ha actualizado, manda el archivo
        (así no se cuenta dos veces) y, si no coincide con el cierre, se avisa.
        """
        bancos = self.datos.get("bancos", {})
        previos = [k for k in bancos if k < self.periodo]
        saldos = {c: s for c, _, s in apertura}
        for cuenta, d in (bancos[max(previos)] if previos else {}).items():
            archivo, visto, cierre = saldos.get(cuenta, CERO), Decimal(d["sumas"]), Decimal(d["cierre"])
            if archivo == visto:
                saldos[cuenta] = cierre
            elif archivo != cierre:
                avisos.append(Aviso("SALDO_BANCO_DIFIERE", cuenta, f"sumas_saldos.xlsx se ha cambiado y da {euros(archivo)}, pero el mes anterior cerró "
                                    f"con {euros(cierre)}. Se usa el de sumas_saldos.xlsx; comprobarlo con el extracto.", True))
        return [(c, "", s) for c, s in saldos.items()]

    def guarda(self, partidas, apertura, apertura_bancos, asientos):
        """Guarda lo pendiente y el saldo contable de cada banco al cierre."""
        archivo = {c: s for c, _, s in apertura}
        cierre = {c: s for c, _, s in apertura_bancos if c.startswith("572")}
        for a in asientos:
            for c, debe, haber in a.lineas:
                if c.startswith("572"):
                    cierre[c] = cierre.get(c, CERO) + debe - haber
        self.datos.setdefault("bancos", {})[self.periodo] = {c: {"sumas": str(archivo.get(c, CERO)), "cierre": str(s)} for c, s in cierre.items()}
        self.datos[self.periodo] = [_a_dict(p) for p in partidas]
        self.ruta.write_text(json.dumps(self.datos, indent=1, sort_keys=True, ensure_ascii=False), "utf-8")
