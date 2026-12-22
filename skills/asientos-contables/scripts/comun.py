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


IGNORADOS = {"desktop.ini", "thumbs.db", ".ds_store", ".gitkeep"}


def ignorable(ruta):
    """Basura del sistema (ocultos, temporales de Office, thumbs.db...) que no merece un aviso."""
    n = Path(ruta).name
    return n.startswith((".", "~$")) or n.lower() in IGNORADOS


def redondea(x):
    return Decimal(x).quantize(CENT, ROUND_HALF_UP)


def _agrupado(partes):
    return 1 <= len(partes[0]) <= 3 and all(len(p) == 3 for p in partes[1:])


def importe(texto):
    """Importe en cualquier formato habitual: '1.234,56 €', '1,234.56', '1234.56', '1.200', '-3.2' o número de Excel.

    Un importe ambiguo ('1,234') o que no es un número lanza ValueError: nunca se adivina.
    """
    if texto is None or texto == "":
        return CERO
    if isinstance(texto, (int, float, Decimal)):
        return redondea(str(texto))
    original = str(texto)
    t = re.sub(r"[^\d,.\-]", "", original.replace("−", "-"))
    negativo = t.count("-") == 1 and (t.startswith("-") or t.endswith("-"))
    cuerpo = t.strip("-")
    if "-" in cuerpo or t.count("-") > 1 or not re.fullmatch(r"\d[\d.,]*", cuerpo):
        raise ValueError(f"«{original}» no es un importe")
    ambiguo = ValueError(f"el importe «{original}» es ambiguo: no se sabe si la coma o el punto son decimales")
    if "," in cuerpo and "." in cuerpo:
        dec = "," if cuerpo.rfind(",") > cuerpo.rfind(".") else "."
        miles = "." if dec == "," else ","
        entero, _, frac = cuerpo.rpartition(dec)
        if dec in entero or not frac or not _agrupado(entero.split(miles)):
            raise ambiguo
        valor = entero.replace(miles, "") + "." + frac
    elif "," in cuerpo or "." in cuerpo:
        sep = "," if "," in cuerpo else "."
        partes = cuerpo.split(sep)
        if len(partes) > 2:
            if not _agrupado(partes):
                raise ambiguo
            valor = "".join(partes)
        else:
            izq, der = partes
            if not izq or not der:
                raise ambiguo
            if len(der) <= 2:
                valor = f"{izq}.{der}"
            elif len(der) == 3 and izq.strip("0") == "":
                valor = f"{izq}.{der}"  # 0,125
            elif len(der) == 3 and sep == "." and _agrupado(partes):
                valor = izq + der  # 1.200 -> 1200 (miles a la española)
            else:
                raise ambiguo
    else:
        valor = cuerpo
    return redondea(("-" if negativo else "") + valor)


def euros(x):
    return f"{x:,.2f}".replace(",", "#").replace(".", ",").replace("#", ".")


MESES = {"enero": 1, "febrero": 2, "marzo": 3, "abril": 4, "mayo": 5, "junio": 6, "julio": 7, "agosto": 8,
         "septiembre": 9, "setiembre": 9, "octubre": 10, "noviembre": 11, "diciembre": 12}


def _mes(palabra):
    p = re.sub(r"\W", "", unicodedata.normalize("NFKD", palabra.lower()).encode("ascii", "ignore").decode())
    if p in MESES:
        return MESES[p]
    return next((n for m, n in MESES.items() if len(p) >= 3 and m.startswith(p)), None)


def fecha(texto):
    """date a partir de 2026-10-05, 05/10/2026, 5.10.2026 o '5 de octubre de 2026'. None si no hay fecha válida."""
    if isinstance(texto, datetime):
        return texto.date()
    if isinstance(texto, date):
        return texto
    t = str(texto)
    candidatos = []
    for m in re.finditer(r"(\d{4})-(\d{1,2})-(\d{1,2})", t):
        candidatos.append((m.start(), int(m.group(1)), int(m.group(2)), int(m.group(3))))
    for m in re.finditer(r"(\d{1,2})[/.\-](\d{1,2})[/.\-](\d{4})", t):
        candidatos.append((m.start(), int(m.group(3)), int(m.group(2)), int(m.group(1))))
    for m in re.finditer(r"(\d{1,2})\s+(?:de\s+)?([A-Za-zÁÉÍÓÚáéíóúñÑ]{3,})\.?\s+(?:de\s+)?(\d{4})", t):
        mes = _mes(m.group(2))
        if mes:
            candidatos.append((m.start(), int(m.group(3)), mes, int(m.group(1))))
    for _, a, mes, d in sorted(candidatos):
        try:
            return date(a, mes, d)
        except ValueError:
            continue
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
    if len(n) == 11 and n.startswith("ES"):  # prefijo de país: se comprueba el NIF sin él
        n = n[2:]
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
