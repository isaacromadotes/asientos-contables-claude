"""Extrae los datos de facturas en PDF. Si una página no tiene texto, usa OCR (Tesseract).

También lee `facturas_manual.csv` (o `.xlsx`): la vía alternativa para las facturas que el motor no consigue leer.
"""
import csv
import io
import re
import shutil
import subprocess
import tempfile
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path

import openpyxl
import pdfplumber

from comun import CERO, Aviso, fecha, importe, ignorable, norm, redondea, solo_alnum, zona
from duplicados import sha256

_NUM = r"(?:\d{1,3}(?:[.,]\d{3})*|\d+)"
_MONEDA = r"(?:€|EUR\b|USD\b|US\$|\$|GBP\b|£)"
# Un importe es un número con símbolo de moneda o con exactamente dos decimales (1.234,56 · 1,234.56 · 1234.56)
IMPORTE = re.compile(rf"(?<![\d.,])-?\s?(?:{_NUM}(?:[.,]\d{{1,2}})?\s*{_MONEDA}|{_NUM}[.,]\d{{2}}(?!\d|[.,]\d))")
MONEDAS = ((r"USD|US\$|\$", "USD"), (r"GBP|£", "GBP"))
_ETIQUETA_NIF = (r"C\.?\s?I\.?\s?F\.?|N\.?\s?I\.?\s?F\.?|VAT(?:\s*(?:ID|No\.?|number|reg(?:istration)?\.?\s*(?:no\.?|number)?))?|"
                 r"USt\.?-?\s?Id\.?-?\s?Nr\.?|UID(?:-?Nr\.?)?|TVA|P\.?\s?IVA|Partita\s+IVA|Tax\s+ID")
NIF_ETIQUETADO = re.compile(rf"\b(?:{_ETIQUETA_NIF})(?:\s*/\s*(?:NIF|CIF))?\s*(?:-?IVA)?\s*[:.]?\s*((?=[A-Z0-9\-]*\d)[A-Z0-9][A-Z0-9\-]{{6,}})", re.I)
# Sin etiqueta solo se reconocen formas inequívocas: NIF/CIF/NIE españoles y NIF-IVA europeos con prefijo de país
_PAISES_NIF = "AT|BE|BG|CY|CZ|DE|DK|EE|EL|FI|FR|HR|HU|IE|IT|LT|LU|LV|MT|NL|PL|PT|RO|SE|SI|SK"
NIF_SIN_ETIQUETA = re.compile(rf"(?<![A-Z0-9\-])((?:ES)?(?:[ABCDEFGHJNPQRSUVW]\d{{7}}[0-9A-J]|[XYZ]\d{{7}}[A-Z]|\d{{8}}[A-Z])|(?:{_PAISES_NIF})(?=[0-9A-Z]*\d{{7}})[0-9A-Z]{{8,12}})(?![A-Z0-9])")


def busca_nif(texto):
    """(NIF sin guiones ni espacios, posición donde empieza) del primer NIF del texto, o (None, -1). Con o sin etiqueta."""
    et, sin = NIF_ETIQUETADO.search(texto), NIF_SIN_ETIQUETA.search(texto)
    m = min((x for x in (et, sin) if x), key=lambda x: x.start(), default=None)
    return (re.sub(r"[\s.\-]", "", m.group(1).upper()), m.start()) if m else (None, -1)


FECHA = r"(\d{1,2}[/.\-]\d{1,2}[/.\-]\d{4}|\d{4}-\d{1,2}-\d{1,2}|\d{1,2}\s+(?:de\s+)?[a-z]{3,}\.?\s+(?:de\s+)?\d{4})"
ETIQUETAS_DATOS = re.compile(r"^(factura|fecha|vencim|facturar a|cliente|proveedor|emisor|receptor|datos|direcc|calle|c/|tel|email|www|concepto|descrip)")


class VariasFacturas(ValueError):
    """El PDF contiene más de una factura."""


@dataclass
class Factura:
    tipo: str
    fichero: str
    hash: str
    huella: str = ""  # clave lógica: emisor + número + importe
    numero: str = ""
    fecha: object = None
    tercero: str = ""
    nif: str = ""
    concepto: str = ""
    notas: str = ""
    base: object = CERO
    ivas: list = field(default_factory=list)  # (tipo %, base, cuota)
    ret_pct: object = None
    retencion: object = CERO
    recargo: object = CERO
    suplidos: object = CERO
    total: object = CERO
    total_doc: object = CERO
    rectificativa: bool = False
    abono_positivo: bool = False  # la rectificativa venía con importes en positivo
    escaneada: bool = False
    zona: str = "ES"
    moneda: str = "EUR"
    tasa: object = None  # unidades de divisa por euro
    total_divisa: object = None
    avisos: list = field(default_factory=list)  # avisos de la lectura que se vuelcan al log

    @property
    def texto(self):
        return norm(f"{self.concepto} {self.notas}")


def nif_limpio(nif):
    n = re.sub(r"[^A-Z0-9]", "", str(nif or "").upper())
    return n[2:] if len(n) == 11 and n.startswith("ES") else n


def busca_tesseract():
    exe = shutil.which("tesseract")
    fijo = Path(r"C:\Program Files\Tesseract-OCR\tesseract.exe")
    return exe or (str(fijo) if fijo.exists() else None)


def _ocr(pagina, exe):
    # El español puede estar en la instalación o en ~/tessdata (no requiere administrador)
    propio = Path.home() / "tessdata"
    extra = ["--tessdata-dir", str(propio)] if (propio / "spa.traineddata").exists() else []
    idiomas = subprocess.run([exe, *extra, "--list-langs"], capture_output=True, text=True).stdout.split()
    ppp = 300
    with tempfile.TemporaryDirectory() as tmp:
        png = Path(tmp) / "p.png"
        pagina.to_image(resolution=ppp).original.save(png)
        tsv = subprocess.run([exe, str(png), "stdout", *extra, "-l", "spa" if "spa" in idiomas else "eng",
                              "--psm", "6", "-c", "tessedit_create_tsv=1"],
                             capture_output=True, timeout=120, check=True).stdout.decode("utf-8")
    k = 72 / ppp
    return [{"text": r["text"], "x0": int(r["left"]) * k, "x1": (int(r["left"]) + int(r["width"])) * k,
             "top": int(r["top"]) * k, "bottom": (int(r["top"]) + int(r["height"])) * k}
            for r in csv.DictReader(io.StringIO(tsv), delimiter="\t", quoting=csv.QUOTE_NONE)
            if re.search(r"[^\s|_—=~\-]", r["text"] or "")]  # descarta restos de líneas y bordes


def leer_filas(ruta):
    """(filas, con_ocr). Cada fila es la lista de palabras a la misma altura, de izquierda a derecha."""
    filas, con_ocr = [], False
    with pdfplumber.open(ruta) as pdf:
        for pag in pdf.pages:
            palabras = pag.extract_words()
            if len(palabras) < 5:
                exe = busca_tesseract()
                if not exe:
                    raise RuntimeError("no tiene texto y Tesseract no está instalado")
                palabras, con_ocr = _ocr(pag, exe), True
            actual = []
            for p in sorted(palabras, key=lambda p: ((p["top"] + p["bottom"]) / 2, p["x0"])):
                medio = (p["top"] + p["bottom"]) / 2
                if actual and abs(medio - (actual[0]["top"] + actual[0]["bottom"]) / 2) > 4:
                    filas.append(sorted(actual, key=lambda q: q["x0"]))
                    actual = []
                actual.append(p)
            if actual:
                filas.append(sorted(actual, key=lambda q: q["x0"]))
    return filas, con_ocr


def _txt(fila):
    return " ".join(p["text"] for p in fila)


def _ultimo(texto):
    m = IMPORTE.findall(texto)
    return importe(m[-1]) if m else None


def _importes(texto):
    return [importe(x) for x in IMPORTE.findall(texto)]


# --- celdas: el texto de cada fila agrupado por columnas ------------------------------------------

def _celdas(fila, hueco=8):
    """Celdas de una fila: palabras contiguas (separadas por menos de `hueco` puntos). Cada celda: (texto, x0, x1)."""
    grupos = []
    for p in fila:
        if grupos and p["x0"] - grupos[-1][-1]["x1"] <= hueco:
            grupos[-1].append(p)
        else:
            grupos.append([p])
    return [(" ".join(w["text"] for w in g), g[0]["x0"], g[-1]["x1"]) for g in grupos]


def _centro(c):
    return (c[1] + c[2]) / 2


def _debajo(celdas, i, celda, tol=70):
    """Texto de la celda de la fila siguiente cuya columna está más cerca de la de `celda`; "" si no hay ninguna cerca."""
    if i + 1 >= len(celdas) or not celdas[i + 1]:
        return ""
    def lejos(d):  # alineadas por el centro o, si la etiqueta es larga y el valor corto, por la izquierda
        return min(abs(_centro(d) - _centro(celda)), abs(d[1] - celda[1]))

    c = min(celdas[i + 1], key=lejos)
    return c[0] if lejos(c) <= tol else ""


def _valor_vecino(celdas, i, k):
    """Valores posibles de una etiqueta sin valor: la celda de su derecha y la de debajo."""
    fila = celdas[i]
    return [x for x in (fila[k + 1][0] if k + 1 < len(fila) else "", _debajo(celdas, i, fila[k])) if x]


# --- número de factura ----------------------------------------------------------------------------

_N = r"n[ºo°*?'](?![a-záéíóúñ])"  # «nº»; el OCR lo lee a veces como «n*», «n?» o «n'»
ETIQUETA_NUMERO = re.compile(
    rf"(?<![a-záéíóúñ])(?:factura(?:\s+(?:rectificativa|simplificada))?(?![a-záéíóúñ]|[-/]\w)|abono(?![a-záéíóúñ]|[-/]\w)|ticket(?![a-záéíóúñ]|[-/]\w)|"
    rf"invoice\s*(?:number|no\.?|nr\.?|num\.?|#)(?![a-záéíóúñ])|n[úu]mero(?:\s+de\s+(?:factura|ticket|abono))?(?![a-záéíóúñ])|n[úu]m(?![a-záéíóúñ])|{_N})"
    rf"(?:\s*(?:n[úu]mero|n[úu]m|{_N}))?\s*[.:#\-]*\s*", re.I)
NO_ES_NUMERO = re.compile(r"(?:total|fecha|base|importe|vencim|subtotal|iva|forma|rectifica(?:\s+a)?\s+la)\b")


def _token_numero(t):
    t = (t or "").strip().lstrip("#").strip(".,;:")
    return t if re.search(r"\d", t) and not fecha(t) and not IMPORTE.fullmatch(t) else ""


def _numero(celdas):
    """Número de factura: lo que sigue a «Factura», «Nº factura», «Número de factura»…, en la misma celda, a su derecha o debajo."""
    for i, fila in enumerate(celdas):
        for k, celda in enumerate(fila):
            t = celda[0]
            if NO_ES_NUMERO.match(norm(t)):
                continue
            for m in ETIQUETA_NUMERO.finditer(t):
                resto = t[m.end():].split()
                if resto and (tok := _token_numero(resto[0])):
                    return tok
                if not resto:
                    for v in _valor_vecino(celdas, i, k):
                        if tok := _token_numero(v.split()[0]):
                            return tok
    return ""


def _numeros_cabecera(lineas):
    """Números de factura de las líneas que abren una factura («Factura nº 123»). Más de uno = varias facturas."""
    out = []
    for t in lineas:
        m = re.match(r"\s*(?:factura rectificativa|factura|abono|nota de abono)\s+(?:n[º°o]?\.?|n[úu]m\w*\.?)\s*[:.]?\s*(\S*\d\S*)", t, re.I)
        if m:
            out.append(solo_alnum(m.group(1)))
    return set(out)


# --- fecha ----------------------------------------------------------------------------------------

def _fecha_factura(lineas, celdas=()):
    """Fecha de la factura: «fecha factura / emisión» primero, luego «fecha», y nunca un vencimiento."""
    for patron in (rf"fecha\s*(?:de\s*)?(?:factura|emision|expedicion)\s*:?\s*{FECHA}", rf"(?<![a-z])fecha\s*:?\s*{FECHA}"):
        for t in lineas:
            m = re.search(patron, norm(t))
            if m and (d := fecha(m.group(1))):
                return d
    for i, fila in enumerate(celdas):  # «Fecha» como cabecera de columna: la fecha está debajo o a la derecha
        for k, celda in enumerate(fila):
            if re.fullmatch(r"fecha(?: de)?(?: factura| emision| expedicion)?:?", norm(celda[0])):
                for v in _valor_vecino(celdas, i, k):
                    if d := fecha(v):
                        return d
    for t in lineas:
        if not re.search(r"vencim|vto\b|pago|plazo", norm(t)) and (d := fecha(t)):
            return d
    return None


# --- partes: proveedor y cliente --------------------------------------------------------------------

ROL = r"facturar a|datos del cliente|cliente|proveedor|emisor|receptor|destinatario|raz[oó]n social|nombre|vendedor|comprador|bill to|sold to"
ETIQUETA_ROL = re.compile(rf"^\s*(?:{ROL})\s*:?\s*", re.I)


def todos_nif(texto):
    """[(NIF, posición)] de cada NIF del texto, en orden, con o sin etiqueta."""
    hallados = []
    for rx in (NIF_ETIQUETADO, NIF_SIN_ETIQUETA):
        hallados += [(m.start(), m.end(), re.sub(r"[\s.\-]", "", m.group(1).upper())) for m in rx.finditer(texto)]
    out, fin = [], -1
    for ini, f, nif in sorted(hallados):
        if ini >= fin:
            out.append((nif, ini))
            fin = f
    return out


DIRECCION = re.compile(r"(?<![a-z])(?:pol[ií]gono|pol\.|p\.\s?i\.|c/|calle|avda?\.?|avenida|paseo|plaza|camino|carretera|ctra\.?|nave|s/n|edificio|"
                       r"planta|urbanizaci[oó]n|c\.?p\.?)(?![a-z])|\b\d{5}\b|\bn[ºo°]\s*\d", re.I)


def _nombre_valido(t):
    n = norm(t)
    return (len(n) >= 3 and re.search(r"[a-z]{3}", n) and not ETIQUETAS_DATOS.match(n) and not todos_nif(t) and not DIRECCION.search(t)
            and not fecha(t) and not re.match(r"(total|base|iva|importe|subtotal|n[ºo]|\d)", n))


def _nombre_de_nif(celdas, i, k, texto, pos):
    """Nombre de la parte cuyo NIF está en la celda (i, k): lo que lo precede en la celda, la celda de la izquierda
    o, subiendo por la misma columna, la primera celda que parezca un nombre."""
    antes = ETIQUETA_ROL.sub("", texto[:pos]).strip(" -·|,;:")
    if _nombre_valido(antes):
        return antes
    celda = celdas[i][k]
    if k and _nombre_valido(c := ETIQUETA_ROL.sub("", celdas[i][k - 1][0]).strip(" -·|,;:")):
        return c
    def arriba(j):
        cerca = [c for c in celdas[j] if abs(_centro(c) - _centro(celda)) <= 90 or abs(c[1] - celda[1]) <= 40]
        return ETIQUETA_ROL.sub("", min(cerca, key=lambda d: abs(d[1] - celda[1]))[0]).strip(" -·|,;:") if cerca else ""

    for j in range(i - 1, max(i - 4, -1), -1):
        if _nombre_valido(c := arriba(j)):
            # Si justo encima hay otra línea que también podría ser el nombre, no se sabe cuál es: no se adivina
            return "" if j and _nombre_valido(arriba(j - 1)) else c
    return ""


def _partes_por_nif(celdas):
    """Todas las partes con NIF, en orden de aparición, para los diseños sin «Emisor/Receptor»."""
    out, vistos = [], set()
    for i, fila in enumerate(celdas):
        for k, (t, *_) in enumerate(fila):
            for nif, pos in todos_nif(t):
                if nif not in vistos:
                    vistos.add(nif)
                    out.append((_nombre_de_nif(celdas, i, k, t, pos), nif))
    return out


def _partes(filas, lineas, celdas):
    """((nombre, nif) emisor, (nombre, nif) receptor, hay_roles). Sin roles completos, emisor y receptor quedan vacíos."""
    for i, f in enumerate(filas):
        rot = {norm(p["text"]).strip(":"): p["x0"] for p in f}
        if "emisor" in rot and "receptor" in rot:
            corte, cols = rot["receptor"] - 5, ([], [])
            for g in filas[i + 1:]:
                if norm(_txt(g)).startswith(("concepto", "base imponible", "descrip")):
                    break
                for col, dentro in zip(cols, (lambda p: p["x0"] < corte, lambda p: p["x0"] >= corte)):
                    t = _txt([p for p in g if dentro(p)])
                    if t:
                        col.append(t)
            return (*tuple((c[0] if c else "", next((n for t in c if (n := busca_nif(t)[0])), "")) for c in cols), True)
    datos, rol = {}, None
    for t in lineas:
        m = re.match(r"\s*(emisor|receptor|cliente|proveedor)\s*:\s*(.+)", t, re.I)
        if m:
            rol = "emisor" if m.group(1).lower() in ("emisor", "proveedor") else "receptor"
            nif, pos = busca_nif(m.group(2))
            nombre = m.group(2)[:pos] if nif else m.group(2)
            datos[rol] = [re.sub(r"\s*\(.*", "", nombre).strip(" -·|,;:"), nif or ""]
            continue
        n, _ = busca_nif(t)
        if n and rol and not datos[rol][1]:
            datos[rol][1] = n
    if len(datos) == 1:  # solo un rol etiquetado («Cliente: …»): la otra parte es el otro NIF del documento
        (rol, (_, nif_rol)), = datos.items()
        otras = [p for p in _partes_por_nif(celdas) if p[1] != nif_limpio(nif_rol)]
        if otras:
            datos["receptor" if rol == "emisor" else "emisor"] = list(otras[0])
    if len(datos) == 2:
        return (*tuple(tuple(datos[r]) for r in ("emisor", "receptor")), True)
    return ("", ""), ("", ""), False


def _identifica_tercero(f, tipo, emisor, receptor, hay_roles, celdas, mi_nif, todo):
    """Fija f.tercero y f.nif. Con el NIF de la empresa se sabe cuál de las partes es la contraparte."""
    mio = nif_limpio(mi_nif)
    if hay_roles:
        partes = [emisor, receptor]
        por_defecto = emisor if tipo == "gasto" else receptor
    else:
        partes = _partes_por_nif(celdas)
        por_defecto = None
        if not partes:
            return  # nada que interpretar: el motivo será la lista de campos que faltan
        if not mio:
            raise ValueError("el diseño no distingue emisor y receptor y no hay NIF de tu empresa: crea empresa.json con {\"nif\": \"...\"}")
    if mio:
        es_mia = [bool(nif_limpio(n)) and nif_limpio(n) == mio for _, n in partes]
        if tipo == "gasto" and hay_roles and es_mia[0] and not es_mia[1]:
            raise ValueError("la factura la emite tu empresa: parece de ingresos y está en gastos")
        if tipo == "ingreso" and hay_roles and es_mia[1] and not es_mia[0]:
            raise ValueError("la factura va dirigida a tu empresa: parece de gastos y está en ingresos")
        otras = [p for p, m in zip(partes, es_mia) if not m and p[0]]
        if any(es_mia):
            if otras:
                f.tercero, f.nif = otras[0]
            return
        if not re.search(r"ticket|simplificad", norm(todo)):
            f.avisos.append(Aviso("EMPRESA_NO_IDENTIFICADA", f.numero, f"{(por_defecto or ('', ''))[0]}: no aparece el NIF de tu empresa ({mi_nif}) en la factura. "
                                  "Comprobar que va a nombre de la empresa.", True))
    if por_defecto is not None:
        f.tercero, f.nif = por_defecto


def normaliza_abono(f):
    """Una rectificativa se trata siempre como abono: todos sus importes en negativo."""
    f.abono_positivo = f.base > 0
    f.base, f.retencion, f.recargo, f.suplidos = (-abs(x) for x in (f.base, f.retencion, f.recargo, f.suplidos))
    f.ivas = [(p, -abs(b), -abs(c)) for p, b, c in f.ivas]
    f.total_doc = -abs(f.total_doc)


def recalcula_total(f):
    f.total = f.base + sum((c for *_, c in f.ivas), CERO) + f.recargo + f.suplidos - f.retencion


def _es_base(n):
    return bool(re.match(r"(?:base imponible|base imp\b\.?|importe base|total base(?: imponible)?|subtotal|(?:importe )?neto(?![a-z])(?!\s+a\s+pagar)|base(?=\s*[:\d€]))", n))


def _es_total(n):
    return bool(re.match(r"(total a pagar|neto a pagar|importe total|total factura|total general|total)\b", n)) and not re.match(
        r"total (iva|impuestos?|retenc\w*|cuota\w*|bruto|descuentos?|recargo|suplidos)", n)


# --- tabla de IVA con cabeceras de columna --------------------------------------------------------

COLUMNAS_IVA = (("base", r"(base( imponible| imp\.?)?)"), ("pct", r"(% ?i\.?v\.?a\.?|i\.?v\.?a\.? ?%|tipo( (de )?i\.?v\.?a\.?)?|i\.?v\.?a\.?|%)"),
                ("cuota", r"(cuota( (de )?i\.?v\.?a\.?)?|importe i\.?v\.?a\.?)"), ("total", r"(total( factura)?|importe total)"))
CABECERA_CONCEPTO = {"cant", "cantidad", "precio", "unitario", "importe", "uds", "ud", "unidades", "total", "base", "subtotal", "iva", "dto", "descuento"}


def _columna(texto):
    t = norm(texto).strip(" .:")
    return next((c for c, patron in COLUMNAS_IVA if re.fullmatch(patron, t)), None)


def _tabla_iva(celdas, i):
    """Tabla de IVA cuya cabecera está en la fila i: cada valor es de la columna de cabecera más cercana.
    Devuelve (lista de (tipo, base, cuota), total de la tabla o None, filas consumidas contando la cabecera)."""
    cabecera = [(_columna(c[0]), _centro(c)) for c in celdas[i]]
    if not {"base", "pct", "cuota"} <= {col for col, _ in cabecera}:
        return [], None, 0
    ivas, totales, n = [], [], 1
    for fila in celdas[i + 1:]:
        valores = {}
        for c in fila:
            col = min(cabecera, key=lambda h: abs(h[1] - _centro(c)))[0]
            valores[col] = c[0]
        base, cuota = (_importes(valores.get(k, "")) for k in ("base", "cuota"))
        pct = re.fullmatch(r"(\d{1,2})(?:[.,]0+)?\s*%?", valores.get("pct", "").strip())
        if not (len(base) == 1 and len(cuota) == 1 and pct):
            break
        ivas.append((int(pct.group(1)), base[0], cuota[0]))
        totales += _importes(valores.get("total", ""))
        n += 1
    return ivas, totales[0] if len(ivas) == 1 and totales else None, n if ivas else 0


def leer_factura(ruta, tipo, mi_nif=None):
    filas, con_ocr = leer_filas(ruta)
    lineas = [_txt(f) for f in filas]
    celdas = [_celdas(f) for f in filas]
    f = Factura(tipo, Path(ruta).name, sha256(Path(ruta)))
    todo = "\n".join(lineas)

    if len(_numeros_cabecera(lineas)) > 1:
        raise VariasFacturas("el PDF contiene varias facturas (" + ", ".join(sorted(_numeros_cabecera(lineas))) + "); sepáralas en un PDF por factura")
    f.numero = _numero(celdas)
    f.fecha = _fecha_factura(lineas, celdas)
    f.rectificativa = bool(re.search(r"rectificativa|nota de abono", norm(todo)))
    f.escaneada = con_ocr or "escanead" in norm(todo)
    emisor, receptor, hay_roles = _partes(filas, lineas, celdas)
    _identifica_tercero(f, tipo, emisor, receptor, hay_roles, celdas, mi_nif, todo)

    if not any(norm(t).startswith(("concepto", "descripcion", "detalle")) for t in lineas):  # cabecera perdida en el OCR
        j = next((i for i, t in enumerate(lineas) if _es_base(norm(t)) and IMPORTE.search(t)), 0)
        if j:
            lineas.insert(j - 1, "Concepto")
            celdas.insert(j - 1, [("Concepto", 0, 0)])
    fase, concepto, notas, base, total, tabla_base = 0, [], [], None, None, CERO
    base_es_subtotal, total_tabla, saltar, filas_tabla = False, None, 0, []
    for i, t in enumerate(lineas):
        if saltar:
            saltar -= 1
            continue
        n = norm(t)
        tabla, total_t, consumidas = _tabla_iva(celdas, i)
        if tabla:
            fase, total_tabla, saltar = 2, total_t, consumidas - 1
            f.ivas += tabla
            tabla_base += sum((b for _, b, _ in tabla), CERO)
            filas_tabla += lineas[i + 1:i + consumidas]
            continue
        if fase == 0:
            if n.startswith(("concepto", "descripcion", "detalle")):
                fase = 1
                resto = re.sub(r"^\W*(?:concepto|descripci[oó]n|detalle)\W*", "", t, flags=re.I)
                palabras = set(re.findall(r"[a-z]+", norm(resto)))  # «Cant. Precio Importe» es cabecera, no concepto
                if resto and not palabras <= CABECERA_CONCEPTO and not norm(resto).startswith(("base", "importe", "total", "cantidad", "precio")):
                    concepto.append(resto)
            continue
        m_multi = re.search(r"\((\d+)\s*%\)\s*:?\s*([\d.,]+)\s*€\W+IVA\s*([\d.,]+)", t)
        fila_tabla = re.fullmatch(rf"\s*(-?\s?{_NUM}(?:[.,]\d{{1,2}})?)\s*(?:€|EUR)?\s+(\d+(?:[.,]\d+)?)\s*%\s+(-?\s?{_NUM}(?:[.,]\d{{1,2}})?)\s*(?:€|EUR)?\s*", t)
        if m_multi:
            f.ivas.append((int(m_multi.group(1)), importe(m_multi.group(2)), importe(m_multi.group(3))))
            notas.append(t)
        elif fila_tabla:  # tabla de base, tipo y cuota
            b, c = importe(fila_tabla.group(1)), importe(fila_tabla.group(3))
            f.ivas.append((int(round(float(fila_tabla.group(2).replace(",", ".")))), b, c))
            tabla_base += b
        elif _es_base(n) and not IMPORTE.search(t):  # cabecera de la tabla de IVA
            fase = 2
        elif _es_base(n) and (base is None or (base_es_subtotal and not n.startswith("subtotal"))):
            # «Subtotal» solo vale de base mientras no aparezca una «Base imponible» (puede haber un descuento entre medias)
            fase, base, base_es_subtotal = 2, _ultimo(t), n.startswith("subtotal")
        elif fase == 1:
            concepto.append(IMPORTE.sub("", t).strip())
        elif (m := re.match(r"(?:cuota\s+)?i\.?v\.?a\.?\s*\(?\s*(?:al\s+)?(\d+(?:[.,]\d+)?)\s*%", n) or re.match(r"(\d+(?:[.,]\d+)?)\s*%\s*(?:de\s+)?i\.?v\.?a(?![a-z])", n)):
            valores = _importes(re.sub(r"\d+(?:[.,]\d+)?\s*%", " ", t))  # «(21,00%)» no es un importe
            pct = int(round(float(m.group(1).replace(",", "."))))
            if pct and valores:
                f.ivas.append((pct, valores[0] if len(valores) > 1 else None, valores[-1]))
            else:
                notas.append(t)
        elif re.match(r"(?:-?\s?\d+(?:[.,]\d+)?\s*%\s*(?:de\s+)?)?(?:retencion|i\.?r\.?p\.?f)", n):
            m = re.search(r"(\d+(?:[.,]\d+)?)\s*%", t)
            f.ret_pct = int(float(m.group(1).replace(",", "."))) if m else None
            f.retencion = abs(_ultimo(t) or CERO)
        elif n.startswith("recargo"):
            f.recargo = _ultimo(t) or CERO
        elif n.startswith("suplido") and total is None:
            f.suplidos = _ultimo(t) or CERO
        elif _es_total(n) and total is None:
            total = _ultimo(t)
        else:
            notas.append(t)

    f.concepto = " ".join(c for c in concepto if c)
    f.notas = " ".join(notas)
    f.zona = zona(f.nif)
    pie = " ".join([t for t in lineas if (_es_base(norm(t)) or _es_total(norm(t))) and IMPORTE.search(t)] + filas_tabla)
    f.moneda = next((m for patron, m in MONEDAS if re.search(patron, pie)), "EUR")
    if base is None and tabla_base:
        base = tabla_base
    f.base = base if base is not None else CERO
    f.ivas = [(p, f.base if b is None else b, c) for p, b, c in f.ivas]
    total = total if total is not None else total_tabla
    f.total_doc = total if total is not None else CERO
    if f.rectificativa:
        normaliza_abono(f)
    recalcula_total(f)
    faltan = [k for k, v in (("número", f.numero), ("fecha", f.fecha), ("tercero", f.tercero),
                             ("base", base), ("total", total)) if v in (None, "")]
    if faltan:
        raise ValueError("no se pudo leer: " + ", ".join(faltan))
    return f


def chequea_iva(f, avisos):
    for pct, b, c in f.ivas:
        if abs(redondea(b * pct / 100) - c) > redondea("0.02"):
            avisos.append(Aviso("IVA_NO_CUADRA", f.numero, f"{f.tercero}: el {pct}% de {b} no da {c}.", True))


def leer_carpeta(carpeta, tipo, avisos, mi_nif=None):
    """Lee todos los PDF de la carpeta. De cada archivo que no se lee queda un aviso crítico."""
    facturas = []
    carpeta = Path(carpeta)
    if not carpeta.is_dir():
        return facturas
    for ruta in sorted(carpeta.iterdir(), key=lambda p: p.name.lower()):
        if ignorable(ruta):
            continue
        if ruta.is_dir():
            avisos.append(Aviso("NO_LEIDO", ruta.name, f"Subcarpeta de {carpeta.name}/: no se leen subcarpetas. Muévela dentro de la carpeta principal.", True))
            continue
        if ruta.suffix.lower() != ".pdf":
            avisos.append(Aviso("NO_LEIDO", ruta.name, f"Formato {ruta.suffix or 'sin extensión'} no soportado en {carpeta.name}/: solo se leen PDF. "
                                "No se ha contabilizado.", True))
            continue
        try:
            f = leer_factura(ruta, tipo, mi_nif)
        except VariasFacturas as e:
            avisos.append(Aviso("VARIAS_FACTURAS", ruta.name, f"No se ha contabilizado: {e}.", True))
            continue
        except Exception as e:  # un PDF ilegible no detiene el lote: queda como aviso crítico
            avisos.append(Aviso("NO_PROCESADA", ruta.name, f"No se ha contabilizado: {e}.", True))
            continue
        avisos.extend(f.avisos)
        chequea_iva(f, avisos)
        facturas.append(f)
    return facturas


# --- vía alternativa: facturas_manual.csv o .xlsx ---------------------------------------------------------

COLUMNAS_MANUAL = ("tipo", "fichero", "numero", "fecha", "tercero", "nif", "concepto", "base", "tipo_iva", "cuota_iva",
                   "retencion_pct", "retencion", "recargo", "suplidos", "total", "moneda", "rectificativa", "confirmada", "notas")
IMPORTES_MANUAL = ("base", "cuota_iva", "retencion", "recargo", "suplidos", "total")
SI = {"si", "s", "1", "x", "true", "yes", "y", "ok"}


def _texto_csv(ruta):
    for cod in ("utf-8-sig", "cp1252"):
        try:
            return Path(ruta).read_text(cod)
        except UnicodeDecodeError:
            pass
    raise ValueError("codificación no reconocida")


def ficheros_manual(datos):
    """Los facturas_manual.* de la carpeta, también los que no se saben leer (.xls, .ods, copias «facturas_manual (1)»...)."""
    return sorted((p for p in Path(datos).iterdir() if p.is_file() and not ignorable(p) and p.name.lower().startswith("facturas_manual")),
                  key=lambda p: p.name.lower())


def _filas_csv(ruta):
    """[(documento, {columna: texto})] de un CSV."""
    lineas = [l for l in _texto_csv(ruta).splitlines() if l.strip() and not l.lstrip().startswith("#")]
    if not lineas:
        return []
    sep = max(";,\t", key=lineas[0].count)
    return [(f"{ruta.name} fila {n}", {norm(k).replace(" ", "_"): (v or "").strip() for k, v in fila.items() if k})
            for n, fila in enumerate(csv.DictReader(lineas, delimiter=sep), 2)]


def _celda(celda, col):
    """Texto de una celda de Excel, como si viniera del CSV. ValueError si Excel ha cambiado el dato y no se puede recuperar."""
    v = celda.value
    if v is None:
        return ""
    if isinstance(v, datetime):  # Excel convierte solo en fecha textos como «10-2026»
        if col != "fecha":
            raise ValueError(f"Excel ha convertido en fecha la columna «{col}»; escríbela con formato de texto")
        return v.date().isoformat()
    if isinstance(v, bool):
        return "sí" if v else "no"
    if isinstance(v, (int, float)):
        if col in ("tipo_iva", "retencion_pct") and "%" in (celda.number_format or ""):
            v = round(v * 100, 4)  # un 21 % de Excel se guarda como 0,21
        if col in IMPORTES_MANUAL:
            return str(importe(v))
        return str(int(v)) if v == int(v) else str(v)
    return str(v).strip()


def _filas_xlsx(ruta, avisos):
    """[(documento, {columna: texto})] de un Excel. La cabecera puede no estar en la primera fila."""
    def cabecera(ws):
        for n, fila in enumerate(ws.iter_rows(values_only=True), 1):
            cols = [norm(c).replace(" ", "_") for c in fila]
            if {"tipo", "numero", "confirmada"} <= set(cols):
                return n, cols
        return None

    libro, formulas = (openpyxl.load_workbook(ruta, data_only=x) for x in (True, False))
    hojas = [(ws, c) for ws in libro.worksheets if (c := cabecera(ws))]
    if not hojas:
        raise ValueError("no encuentro la fila de títulos (tipo, numero, confirmada...). Cada dato debe ir en su columna, como en plantillas/facturas_manual.csv")
    if len(hojas) > 1:
        avisos.append(Aviso("NO_LEIDO", ruta.name, f"Hay facturas en varias hojas: solo se lee «{hojas[0][0].title}». No se han leído: "
                            + ", ".join(f"«{ws.title}»" for ws, _ in hojas[1:]) + ".", True))
    ws, (n_cab, cols) = hojas[0]
    filas = []
    for n, celdas in enumerate(ws.iter_rows(min_row=n_cab + 1), n_cab + 1):
        if str(next((c.value for c in celdas if c.value not in (None, "")), "#")).lstrip().startswith("#"):
            continue  # fila vacía o comentario
        d = {}
        for col, c in zip(cols, celdas):
            if not col:
                continue
            try:
                if c.value is None and formulas[ws.title].cell(n, c.column).value is not None:
                    raise ValueError(f"la columna «{col}» tiene una fórmula sin calcular; abre el Excel, guárdalo y relanza")
                d[col] = _celda(c, col)
            except ValueError as e:
                d[col], d["_error"] = "", str(e)
        filas.append((f"{ruta.name} fila {n}", d))
    return filas


def _filas_manual(datos, avisos):
    """Filas del facturas_manual que se usa. De cualquier otro facturas_manual que quede sin leer se avisa."""
    leidos = []
    for ruta in ficheros_manual(datos):
        lector = {"facturas_manual.csv": _filas_csv, "facturas_manual.xlsx": lambda r: _filas_xlsx(r, avisos)}.get(ruta.name.lower())
        if lector is None:
            avisos.append(Aviso("NO_LEIDO", ruta.name, "No se ha leído: el archivo debe llamarse facturas_manual.csv o facturas_manual.xlsx.", True))
            continue
        try:
            filas = lector(ruta)
        except Exception as e:  # dañado, con contraseña o sin cabecera: no detiene el lote
            avisos.append(Aviso("NO_LEIDO", ruta.name, f"No se ha podido leer: {e}. Sus facturas no se contabilizan.", True))
            continue
        if filas:
            leidos.append((ruta, filas))
    if not leidos:
        return []
    # Con los dos rellenos manda el Excel: es lo que queda al abrir el CSV y guardarlo como .xlsx
    ruta, filas = max(leidos, key=lambda x: x[0].suffix.lower() == ".xlsx")
    for otra, _ in leidos:
        if otra != ruta:
            avisos.append(Aviso("NO_LEIDO", otra.name, f"Hay dos archivos de facturas manuales: se ha usado {ruta.name} y {otra.name} NO se ha leído. "
                                "Deja solo el bueno y relanza.", True))
    return filas


def leer_manual(datos, avisos):
    """Facturas pasadas a mano (por Claude o por el usuario) en facturas_manual.csv o .xlsx. Solo se contabilizan las filas confirmadas."""
    grupos, orden = {}, []
    for doc, d in _filas_manual(datos, avisos):
        if norm(d.get("confirmada")) not in SI:
            avisos.append(Aviso("MANUAL_SIN_CONFIRMAR", doc, f"Factura {d.get('numero', '')} de {d.get('tercero', '')} sin confirmar: no se contabiliza hasta que "
                                "la columna «confirmada» diga «sí».", True))
            continue
        clave = (norm(d.get("tipo")), solo_alnum(d.get("numero")), solo_alnum(d.get("tercero")))
        if clave not in grupos:
            grupos[clave] = []
            orden.append(clave)
        grupos[clave].append((doc, d))
    facturas = []
    for clave in orden:
        doc, d = grupos[clave][0]
        try:
            facturas.append(_factura_manual(grupos[clave], doc))
        except (ValueError, KeyError) as e:
            avisos.append(Aviso("MANUAL_ERROR", doc, f"Factura {d.get('numero', '')} de {d.get('tercero', '')}: {e}. No se contabiliza.", True))
    for f in facturas:
        chequea_iva(f, avisos)
    return facturas


def _factura_manual(filas, doc):
    d = filas[0][1]
    for _, x in filas:
        if x.get("_error"):
            raise ValueError(x["_error"])
        for col in ("tipo_iva", "retencion_pct"):
            if x.get(col) and 0 < importe(x[col].replace("%", "")) < 1:
                raise ValueError(f"la columna «{col}» dice {x[col]}; escribe el porcentaje entero, por ejemplo 21")
    tipo = {"gasto": "gasto", "g": "gasto", "compra": "gasto", "ingreso": "ingreso", "i": "ingreso", "venta": "ingreso"}.get(norm(d.get("tipo")))
    if tipo is None:
        raise ValueError("la columna «tipo» debe ser gasto o ingreso")
    f = Factura(tipo, d.get("fichero") or doc, sha256("manual|" + "|".join(f"{k}={v}" for _, x in filas for k, v in sorted(x.items()))))
    f.numero, f.tercero, f.nif = d.get("numero", ""), d.get("tercero", ""), d.get("nif", "")
    f.fecha = fecha(d.get("fecha"))
    if not (f.numero and f.tercero and f.fecha):
        raise ValueError("faltan número, fecha o tercero (la fecha, como 05/10/2026)")
    f.concepto, f.notas = d.get("concepto", ""), d.get("notas", "")
    f.moneda = (d.get("moneda") or "EUR").upper()
    f.zona = zona(f.nif)
    f.rectificativa = norm(d.get("rectificativa")) in SI
    f.base = sum((importe(x["base"]) for _, x in filas if x.get("base")), CERO)
    for _, x in filas:
        if x.get("tipo_iva") and importe(x["tipo_iva"].replace("%", "")):
            pct = int(importe(x["tipo_iva"].replace("%", "")))
            b = importe(x["base"]) if x.get("base") else f.base
            f.ivas.append((pct, b, importe(x["cuota_iva"]) if x.get("cuota_iva") else redondea(b * pct / 100)))
    f.retencion, f.recargo, f.suplidos = (importe(d.get(k)) for k in ("retencion", "recargo", "suplidos"))
    f.ret_pct = int(importe(d["retencion_pct"].replace("%", ""))) if d.get("retencion_pct") else None
    if f.rectificativa:
        normaliza_abono(f)
    recalcula_total(f)
    f.total_doc = (-abs(importe(d["total"])) if f.rectificativa else importe(d["total"])) if d.get("total") else f.total
    return f
