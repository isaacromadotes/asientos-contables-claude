"""Lee extractos bancarios CSV (separador y formato numérico automáticos) y valida la cadena de saldos."""
import csv
from dataclasses import dataclass
from pathlib import Path

from comun import Aviso, columna, euros, fecha, importe, norm
from duplicados import sha256


@dataclass
class Movimiento:
    banco: str
    cuenta: str
    fila: int
    fecha: object
    concepto: str
    importe: object
    saldo: object
    hash: str

    @property
    def doc(self):
        return f"{self.banco} fila {self.fila}"


def _texto(ruta):
    for cod in ("utf-8-sig", "cp1252"):
        try:
            return Path(ruta).read_text(cod)
        except UnicodeDecodeError:
            pass


def leer_extracto(ruta, plan, avisos):
    lineas = _texto(ruta).splitlines()
    ini = next((i for i, l in enumerate(lineas) if "fecha" in norm(l) and "importe" in norm(l)), None)
    if ini is None:
        avisos.append(Aviso("NO_PROCESADO", Path(ruta).name, "Extracto sin cabecera Fecha/Concepto/Importe.", True))
        return []
    sep = max(";,\t|", key=lineas[ini].count)
    filas = list(csv.reader(lineas[ini:], delimiter=sep))
    cab = filas[0]
    i_f, i_c, i_i, i_s = columna(cab, "fecha"), columna(cab, "concepto", "descripcion"), columna(cab, "importe"), columna(cab, "saldo")
    cuenta = next((c for c, d in plan.cuentas.items() if c.startswith("572")
                   and any(t in norm(Path(ruta).stem) for t in norm(d).split() if len(t) > 3 and t != "banco")), None)
    if not cuenta:
        avisos.append(Aviso("BANCO_SIN_CUENTA", Path(ruta).name, "Ninguna cuenta 572 del plan corresponde a este banco.", True))
        return []
    banco = next(t for t in norm(plan.cuentas[cuenta]).split() if t in norm(Path(ruta).stem) and len(t) > 3).upper()
    movs, saldo_previo = [], None
    for n, f in enumerate(filas[1:], ini + 2):
        if len(f) <= max(i_f, i_c, i_i) or not fecha(f[i_f]):
            continue
        imp = importe(f[i_i])
        saldo = importe(f[i_s]) if i_s is not None else None
        if saldo_previo is not None and saldo is not None and saldo_previo + imp != saldo:
            avisos.append(Aviso("SALDO_EXTRACTO", f"{banco} fila {n}", f"El saldo {euros(saldo)} no es el anterior más {euros(imp)}.", True))
        saldo_previo = saldo
        if imp:
            movs.append(Movimiento(banco, cuenta, n, fecha(f[i_f]), f[i_c].strip(), imp, saldo,
                                   sha256(f"{banco}|{f[i_f]}|{f[i_c]}|{imp}|{saldo}")))
    return movs


def leer_carpeta(carpeta, plan, avisos):
    movs = []
    for ruta in sorted(Path(carpeta).glob("*")):
        if ruta.suffix.lower() == ".csv":
            movs += leer_extracto(ruta, plan, avisos)
        elif ruta.suffix.lower() == ".pdf":
            avisos.append(Aviso("NO_PROCESADO", ruta.name, "Los extractos en PDF aún no están soportados: expórtalo a CSV.", True))
    return movs
