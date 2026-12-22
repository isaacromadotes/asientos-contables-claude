"""Lee extractos bancarios CSV y valida la cadena de saldos.

Admite separador y formato numérico automáticos, columna Importe o columnas Cargo/Abono (Debe/Haber), extractos sin
saldo y extractos ordenados del más nuevo al más antiguo. La cuenta 572 se elige por la configuración
(cuentas_bancos.csv), por el IBAN o por el nombre del archivo; si hay dudas entre dos cuentas, se avisa y no se lee.
"""
import csv
import re
from dataclasses import dataclass
from pathlib import Path

from comun import Aviso, columna, euros, fecha, ignorable, importe, norm, solo_alnum
from duplicados import sha256

IBAN = re.compile(r"\b[A-Z]{2}\d{2}(?:\s?\d{4}){5}\b")
PALABRAS_BANCO_NO_DISTINTIVAS = {"banco", "cuenta", "corriente"}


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
    raise ValueError("codificación no reconocida")


def leer_config(ruta, plan, avisos):
    """cuentas_bancos.csv: patron;cuenta. El patrón es un trozo del IBAN o del nombre del archivo."""
    ruta = Path(ruta)
    if not ruta.exists():
        return []
    lineas = [l for l in _texto(ruta).splitlines() if l.strip() and not l.lstrip().startswith("#")]
    if not lineas:
        return []
    sep = max(";,\t", key=lineas[0].count)
    config = []
    for fila in list(csv.reader(lineas, delimiter=sep))[1:]:
        if len(fila) < 2:
            continue
        patron, cuenta = solo_alnum(fila[0]), fila[1].strip()
        if not patron or cuenta not in plan or not cuenta.startswith("572"):
            avisos.append(Aviso("CONFIG_BANCOS", ruta.name, f"La regla «{fila[0]} → {fila[1]}» no vale: la cuenta debe ser una 572 del plan. Se ignora.", True))
            continue
        config.append((patron, cuenta))
    return config


def elige_cuenta(ruta, texto, plan, config):
    """(cuenta, None) o (None, motivo)."""
    stem = norm(Path(ruta).stem)
    plano = solo_alnum(Path(ruta).stem)
    ibans = {solo_alnum(i) for i in IBAN.findall(texto.upper())} | {solo_alnum(i) for i in IBAN.findall(Path(ruta).stem.upper())}
    for patron, cuenta in config:
        if patron in plano or any(patron in i for i in ibans):
            return cuenta, None
    bancarias = {c: d for c, d in plan.cuentas.items() if c.startswith("572")}
    por_iban = [c for c, d in bancarias.items() if any(i in solo_alnum(d) for i in ibans)]
    if len(por_iban) == 1:
        return por_iban[0], None
    puntos = {c: sum(t in stem for t in norm(d).split() if len(t) > 3 and t not in PALABRAS_BANCO_NO_DISTINTIVAS) for c, d in bancarias.items()}
    mejor = max(puntos.values(), default=0)
    if mejor == 0:
        return None, "Ninguna cuenta 572 del plan corresponde a este banco."
    ganadoras = [c for c, p in puntos.items() if p == mejor]
    if len(ganadoras) > 1:
        return None, (f"Hay varias cuentas posibles ({', '.join(f'{c} {bancarias[c]}' for c in ganadoras)}). Pon en el nombre del archivo algo que distinga "
                      "la cuenta (por ejemplo «santander_nominas_octubre.csv»), el IBAN, o una regla en cuentas_bancos.csv.")
    return ganadoras[0], None


def _etiqueta(plan, cuenta, ruta):
    """Nombre corto del banco para trazar los movimientos. Si dos cuentas comparten banco, se añade el código de cuenta."""
    stem = norm(Path(ruta).stem)
    palabras = [t for t in norm(plan.cuentas[cuenta]).split() if len(t) > 3]
    banco = next((t for t in palabras if t in stem and t not in PALABRAS_BANCO_NO_DISTINTIVAS), None) or \
        next((t for t in palabras if t not in PALABRAS_BANCO_NO_DISTINTIVAS), cuenta)
    if any(c != cuenta and c.startswith("572") and banco in norm(d) for c, d in plan.cuentas.items()):
        return f"{banco.upper()}-{cuenta}"
    return banco.upper()


def _cabecera(lineas):
    for i, l in enumerate(lineas):
        n = norm(l)
        if "fecha" in n and ("importe" in n or ("cargo" in n and "abono" in n) or ("debe" in n and "haber" in n)):
            return i
    return None


def leer_extracto(ruta, plan, avisos, config=()):
    try:
        texto = _texto(ruta)
    except ValueError as e:
        avisos.append(Aviso("NO_PROCESADO", Path(ruta).name, f"No se puede leer el extracto: {e}.", True))
        return []
    lineas = texto.splitlines()
    ini = _cabecera(lineas)
    if ini is None:
        avisos.append(Aviso("NO_PROCESADO", Path(ruta).name, "Extracto sin cabecera con Fecha, Concepto e Importe (o Cargo y Abono).", True))
        return []
    cuenta, motivo = elige_cuenta(ruta, "\n".join(lineas[:ini]), plan, config)
    if not cuenta:
        tipo = "BANCO_AMBIGUO" if motivo.startswith("Hay varias") else "BANCO_SIN_CUENTA"
        avisos.append(Aviso(tipo, Path(ruta).name, motivo + " No se ha leído el extracto.", True))
        return []
    sep = max(";,\t|", key=lineas[ini].count)
    filas = list(csv.reader(lineas[ini:], delimiter=sep))
    cab = filas[0]
    i_f, i_c = columna(cab, "fecha"), columna(cab, "concepto", "descripcion", "detalle", "movimiento")
    i_i, i_s = columna(cab, "importe"), columna(cab, "saldo")
    i_cargo, i_abono = columna(cab, "cargo", "debe", "adeudo", "salida"), columna(cab, "abono", "haber", "ingreso", "entrada")
    if i_f is None or i_c is None or (i_i is None and (i_cargo is None or i_abono is None)):
        avisos.append(Aviso("NO_PROCESADO", Path(ruta).name, "Extracto sin columna de concepto o de importe (Importe, o Cargo y Abono).", True))
        return []
    banco = _etiqueta(plan, cuenta, ruta)
    if i_s is None:
        avisos.append(Aviso("EXTRACTO_SIN_SALDO", banco, f"El extracto {Path(ruta).name} no trae columna de saldo: no se puede comprobar la cadena de saldos "
                            "ni cuadrar con el banco."))

    def celda(f, i):
        return f[i].strip() if i is not None and i < len(f) else ""

    filas_ok = []
    for n, f in enumerate(filas[1:], ini + 2):
        if len(f) <= max(x for x in (i_f, i_c) if x is not None) or not fecha(f[i_f]):
            continue
        doc = f"{banco} fila {n}"
        try:
            if celda(f, i_i):
                imp = importe(celda(f, i_i))
            else:
                imp = abs(importe(celda(f, i_abono))) - abs(importe(celda(f, i_cargo)))
            saldo = importe(celda(f, i_s)) if celda(f, i_s) else None
        except ValueError as e:
            avisos.append(Aviso("IMPORTE_AMBIGUO", doc, f"«{f[i_c].strip()}»: {e}. Se ha dejado el movimiento sin contabilizar; corrige el extracto.", True))
            filas_ok.append((n, f, None, None))
            continue
        filas_ok.append((n, f, imp, saldo))
    fechas = [fecha(f[i_f]) for _, f, *_ in filas_ok]
    if len(fechas) > 1 and fechas[0] > fechas[-1]:  # del más nuevo al más antiguo: se lee al revés
        filas_ok.reverse()
    movs, saldo_previo = [], None
    for n, f, imp, saldo in filas_ok:
        if imp is None:
            saldo_previo = None
            continue
        if saldo_previo is not None and saldo is not None and saldo_previo + imp != saldo:
            avisos.append(Aviso("SALDO_EXTRACTO", f"{banco} fila {n}", f"El saldo {euros(saldo)} no es el anterior más {euros(imp)}.", True))
        saldo_previo = saldo
        if imp:
            movs.append(Movimiento(banco, cuenta, n, fecha(f[i_f]), f[i_c].strip(), imp, saldo,
                                   sha256(f"{banco}|{f[i_f]}|{f[i_c]}|{imp}|{saldo}")))
    return movs


def leer_carpeta(carpeta, plan, avisos, config=()):
    movs = []
    carpeta = Path(carpeta)
    if not carpeta.is_dir():
        return movs
    for ruta in sorted(carpeta.iterdir(), key=lambda p: p.name.lower()):
        if ignorable(ruta):
            continue
        if ruta.is_dir():
            avisos.append(Aviso("NO_LEIDO", ruta.name, "Subcarpeta de extractos/: no se leen subcarpetas.", True))
        elif ruta.suffix.lower() == ".csv":
            movs += leer_extracto(ruta, plan, avisos, config)
        elif ruta.suffix.lower() == ".pdf":
            avisos.append(Aviso("NO_PROCESADO", ruta.name, "Los extractos en PDF aún no están soportados: expórtalo a CSV.", True))
        else:
            avisos.append(Aviso("NO_LEIDO", ruta.name, f"Formato {ruta.suffix or 'sin extensión'} no soportado en extractos/: solo se leen CSV. "
                                "Exporta el extracto a CSV desde tu banco.", True))
    return movs
