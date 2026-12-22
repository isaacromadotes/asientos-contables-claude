"""Utilidades compartidas: importes, texto, NIF, plan de cuentas y avisos."""
import re
import unicodedata
from dataclasses import dataclass, field
from datetime import date, datetime
from decimal import ROUND_HALF_UP, Decimal
from pathlib import Path

import openpyxl

CENT = Decimal("0.01")
CERO = Decimal("0")
UE = {"AT", "BE", "BG", "CY", "CZ", "DE", "DK", "EE", "EL", "FI", "FR", "HR", "HU", "IE",
      "IT", "LT", "LU", "LV", "MT", "NL", "PL", "PT", "RO", "SE", "SI", "SK", "XI"}
VACIAS = {"proveedor", "proveedores", "cliente", "clientes", "acreedor", "acreedores", "generales",
          "nacionales", "intracom", "extracom", "moroso", "empresas", "para", "with", "corp"}


def redondea(x):
    return Decimal(x).quantize(CENT, ROUND_HALF_UP)


def importe(texto):
    """'1.234,56 €', '1.200', '-3.2' o número de Excel -> Decimal."""
    if texto is None or texto == "":
        return CERO
    if isinstance(texto, (int, float, Decimal)):
        return redondea(str(texto))
    t = re.sub(r"[^\d,.\-]", "", str(texto).replace("−", "-"))
    if "," in t:
        t = t.replace(".", "").replace(",", ".")
    elif re.fullmatch(r"-?\d{1,3}(\.\d{3})+", t):
        t = t.replace(".", "")
    return redondea(t)


def euros(x):
    return f"{x:,.2f}".replace(",", "#").replace(".", ",").replace("#", ".")


def fecha(texto):
    if isinstance(texto, datetime):
        return texto.date()
    if isinstance(texto, date):
        return texto
    m = re.search(r"(\d{4})-(\d{1,2})-(\d{1,2})", str(texto))
    if m:
        return date(*map(int, m.groups()))
    m = re.search(r"(\d{1,2})[/.\-](\d{1,2})[/.\-](\d{4})", str(texto))
    if m:
        d, mes, a = map(int, m.groups())
        return date(a, mes, d)
    return None


def norm(texto):
    t = unicodedata.normalize("NFKD", str(texto or "")).encode("ascii", "ignore").decode()
    return re.sub(r"\s+", " ", t.lower()).strip()


def solo_alnum(texto):
    return re.sub(r"[^a-z0-9]", "", norm(texto))


def tokens(texto):
    return {t for t in re.findall(r"[a-z]{4,}", norm(texto)) if t not in VACIAS}


def nif_valido(nif):
    """True/False para NIF/CIF español; None si es extranjero o no se reconoce."""
    n = re.sub(r"[^A-Z0-9]", "", str(nif or "").upper())
    if re.fullmatch(r"[0-9XYZ]\d{7}[A-Z]", n):
        num = int(n[:8].translate(str.maketrans("XYZ", "012")))
        return "TRWAGMYFPDXBNJZSQVHLCKE"[num % 23] == n[8]
    if re.fullmatch(r"[ABCDEFGHJNPQRSUVW]\d{7}[0-9A-J]", n):
        pares = sum(int(c) for c in n[2:8:2])
        impares = sum(sum(divmod(int(c) * 2, 10)) for c in n[1:8:2])
        control = (10 - (pares + impares) % 10) % 10
        return n[8] in (str(control), "JABCDEFGHI"[control])
    return None


def zona(nif):
    """ES, UE o EXTRA según el NIF de la contraparte."""
    n = re.sub(r"[^A-Z0-9]", "", str(nif or "").upper())
    if not n or nif_valido(n) is not None:
        return "ES"
    if n[:2] == "ES":
        return "ES"
    if n[:2] in UE:
        return "UE"
    return "EXTRA" if re.match(r"[A-Z]{2}", n) else "ES"


@dataclass
class Aviso:
    tipo: str
    doc: str
    texto: str
    critico: bool = False


@dataclass
class Asiento:
    fecha: date
    concepto: str
    doc: str
    hash: str
    lineas: list = field(default_factory=list)  # (cuenta, debe, haber)
    origen: str = ""
    dudoso: bool = False

    def linea(self, cuenta, debe=CERO, haber=CERO):
        """Añade una línea; un importe negativo pasa a la columna contraria."""
        neto = redondea(debe) - redondea(haber)
        if neto > 0:
            self.lineas.append((cuenta, neto, CERO))
        elif neto < 0:
            self.lineas.append((cuenta, CERO, -neto))

    @property
    def descuadre(self):
        return sum((d - h for _, d, h in self.lineas), CERO)


def filas_excel(ruta):
    ws = openpyxl.load_workbook(ruta, data_only=True).worksheets[0]
    return [list(f) for f in ws.iter_rows(values_only=True) if any(v not in (None, "") for v in f)]


def columna(cabecera, *nombres):
    """Índice de la primera cabecera que empieza por alguno de los nombres."""
    for n in nombres:
        for i, c in enumerate(cabecera):
            if norm(c).startswith(norm(n)):
                return i
    return None


class Plan:
    """Plan de cuentas del usuario. Nunca devuelve una cuenta que no exista en él."""

    def __init__(self, ruta):
        filas = filas_excel(ruta)
        cab = filas[0]
        ic, idesc = columna(cab, "codigo"), columna(cab, "descripcion")
        if ic is None or idesc is None:
            raise ValueError(f"{Path(ruta).name}: faltan las columnas Código y Descripción")
        self.cuentas = {str(f[ic]).strip(): str(f[idesc] or "") for f in filas[1:]
                        if re.fullmatch(r"\d{3,}", str(f[ic]).strip())}

    def __contains__(self, cuenta):
        return cuenta in self.cuentas

    def busca(self, prefijos, *pistas):
        """(cuenta, segura): primera cuenta del prefijo cuya descripción contiene una pista."""
        prefijos = (prefijos,) if isinstance(prefijos, str) else tuple(prefijos)
        cand = [c for c in self.cuentas if c.startswith(prefijos)]
        for p in pistas:
            for c in cand:
                if re.search(rf"(?<![a-z0-9]){re.escape(norm(p))}", norm(self.cuentas[c])):
                    return c, True
        return (cand[0], not pistas) if cand else (None, False)

    def parecida(self, prefijos, texto, minimo=0.5):
        """Cuenta del prefijo cuya descripción más se parece al texto, o None."""
        t = tokens(texto)
        siglas = "".join(p[0] for p in re.findall(r"[a-z]+", norm(texto)))
        mejor, nota = None, 0
        for c, desc in self.cuentas.items():
            if not c.startswith(tuple(prefijos)):
                continue
            d = tokens(re.split(r"\s-\s", desc, maxsplit=1)[-1])
            comunes = d & t
            n = len(comunes) + len(comunes) / len(d) if d and len(comunes) / len(d) >= minimo else 0
            if any(len(s) >= 3 and siglas.startswith(s) for s in re.findall(r"\b[a-z]{3}\b", norm(desc))
                   if s not in ("del", "los", "las", "con", "por")):
                n += 1
            if n > nota:
                mejor, nota = c, n
        return mejor
