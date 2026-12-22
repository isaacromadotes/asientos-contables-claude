"""Extrae los datos de facturas en PDF. Si una página no tiene texto, usa OCR (Tesseract).

También lee `facturas_manual.csv`: la vía alternativa para las facturas que el motor no consigue leer.
"""
import csv
import io
import re
import shutil
import subprocess
import tempfile
from dataclasses import dataclass, field
from pathlib import Path

import pdfplumber

from comun import CERO, Aviso, fecha, importe, ignorable, norm, redondea, solo_alnum, zona
from duplicados import sha256

_NUM = r"(?:\d{1,3}(?:[.,]\d{3})*|\d+)"
_MONEDA = r"(?:€|EUR\b|USD\b|US\$|\$|GBP\b|£)"
# Un importe es un número con símbolo de moneda o con exactamente dos decimales (1.234,56 · 1,234.56 · 1234.56)
IMPORTE = re.compile(rf"(?<![\d.,])-?\s?(?:{_NUM}(?:[.,]\d{{1,2}})?\s*{_MONEDA}|{_NUM}[.,]\d{{2}}(?!\d|[.,]\d))")
MONEDAS = ((r"USD|US\$|\$", "USD"), (r"GBP|£", "GBP"))
NIF = re.compile(r"\b(?:C\.?\s?I\.?\s?F\.?|N\.?\s?I\.?\s?F\.?|VAT)(?:\s*/\s*(?:NIF|CIF))?\s*(?:-?IVA)?\s*:?\s*((?=[A-Z0-9\-]*\d)[A-Z0-9][A-Z0-9\-]{6,})", re.I)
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


def _numero_en(t):
    m = re.search(r"\b(?:n[º°o]|n[úu]m(?:ero)?|n(?=[^\w\s]))[^\w\s]{0,2}(?:\s+(\S+)|$)", t, re.I)
    return m


def _numeros_cabecera(lineas):
    """Números de factura de las líneas que abren una factura («Factura nº 123»). Más de uno = varias facturas."""
    out = []
    for t in lineas:
        m = re.match(r"\s*(?:factura rectificativa|factura|abono|nota de abono)\s+(?:n[º°o]?\.?|n[úu]m\w*\.?)\s*[:.]?\s*(\S*\d\S*)", t, re.I)
        if m:
            out.append(solo_alnum(m.group(1)))
    return set(out)


def _fecha_factura(lineas):
    """Fecha de la factura: «fecha factura / emisión» primero, luego «fecha», y nunca un vencimiento."""
    for patron in (rf"fecha\s*(?:de\s*)?(?:factura|emision|expedicion)\s*:?\s*{FECHA}", rf"(?<![a-z])fecha\s*:?\s*{FECHA}"):
        for t in lineas:
            m = re.search(patron, norm(t))
            if m and (d := fecha(m.group(1))):
                return d
    for t in lineas:
        if not re.search(r"vencim|vto\b|pago|plazo", norm(t)) and (d := fecha(t)):
            return d
    return None


def _nombre_antes_de_nif(lineas, i):
    """Nombre de la parte cuyo NIF está en la línea i: lo que precede al NIF en la línea o la línea anterior."""
    antes = re.split(NIF, lineas[i])[0]
    antes = re.sub(r"^\s*(facturar a|cliente|proveedor|emisor|receptor|raz[oó]n social|nombre)\s*:\s*", "", antes, flags=re.I).strip(" -·|,;:")
    if len(antes) >= 3:
        return antes
    for j in range(i - 1, max(i - 3, -1), -1):
        c = re.sub(r"^\s*(facturar a|cliente|proveedor|emisor|receptor|raz[oó]n social|nombre)\s*:\s*", "", lineas[j], flags=re.I).strip()
        if c and not ETIQUETAS_DATOS.match(norm(c)) and not NIF.search(c):
            return c
    return ""


def _partes(filas, lineas):
    """((nombre, nif) emisor, (nombre, nif) receptor, hay_roles). Sin roles etiquetados, emisor y receptor quedan vacíos."""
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
            return (*tuple((c[0] if c else "", next((m.group(1) for t in c if (m := NIF.search(t))), "")) for c in cols), True)
    datos, rol = {}, None
    for t in lineas:
        m = re.match(r"\s*(emisor|receptor|cliente|proveedor)\s*:\s*(.+)", t, re.I)
        if m:
            rol = "emisor" if m.group(1).lower() in ("emisor", "proveedor") else "receptor"
            datos[rol] = [re.sub(r"\s*\(.*", "", m.group(2)), ""]
        n = NIF.search(t)
        if n and rol and not datos[rol][1]:
            datos[rol][1] = n.group(1)
    if datos:
        return (*tuple(tuple(datos.get(r, ("", ""))) for r in ("emisor", "receptor")), True)
    return ("", ""), ("", ""), False


def _partes_por_nif(lineas):
    """Todas las partes con NIF, en orden de aparición, para los diseños sin «Emisor/Receptor»."""
    out = []
    for i, t in enumerate(lineas):
        m = NIF.search(t)
        if m:
            out.append((_nombre_antes_de_nif(lineas, i), m.group(1)))
    return out


def _identifica_tercero(f, tipo, emisor, receptor, hay_roles, lineas, mi_nif, todo):
    """Fija f.tercero y f.nif. Con el NIF de la empresa se sabe cuál de las partes es la contraparte."""
    mio = nif_limpio(mi_nif)
    if hay_roles:
        partes = [emisor, receptor]
        por_defecto = emisor if tipo == "gasto" else receptor
    else:
        partes = _partes_por_nif(lineas)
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
    return bool(re.match(r"(?:base imponible|base imp\b\.?|importe base|total base(?: imponible)?|subtotal|base(?=\s*[:\d€]))", n))


def _es_total(n):
    return bool(re.match(r"(total a pagar|importe total|total factura|total general|total)\b", n)) and not re.match(
        r"total (iva|impuestos?|retenc\w*|cuota\w*|bruto|descuentos?|recargo|suplidos)", n)


def leer_factura(ruta, tipo, mi_nif=None):
    filas, con_ocr = leer_filas(ruta)
    lineas = [_txt(f) for f in filas]
    f = Factura(tipo, Path(ruta).name, sha256(ruta))
    todo = "\n".join(lineas)

    if len(_numeros_cabecera(lineas)) > 1:
        raise VariasFacturas("el PDF contiene varias facturas (" + ", ".join(sorted(_numeros_cabecera(lineas))) + "); sepáralas en un PDF por factura")
    for i, t in enumerate(lineas):
        # El OCR suele leer «nº» como «n*», «n?» o «n'»
        m = _numero_en(t)
        if m and re.search(r"factura|abono|ticket|n[uú]m", t, re.I):
            siguiente = lineas[i + 1].split()[0] if i + 1 < len(lineas) and lineas[i + 1].split() else ""
            f.numero = next((x for x in (m.group(1) or "", siguiente) if re.search(r"\d", x)), "")
            if f.numero:
                break
    f.fecha = _fecha_factura(lineas)
    f.rectificativa = bool(re.search(r"rectificativa|nota de abono", norm(todo)))
    f.escaneada = con_ocr or "escanead" in norm(todo)
    emisor, receptor, hay_roles = _partes(filas, lineas)
    _identifica_tercero(f, tipo, emisor, receptor, hay_roles, lineas, mi_nif, todo)

    if not any(norm(t).startswith(("concepto", "descripcion", "detalle")) for t in lineas):  # cabecera perdida en el OCR
        j = next((i for i, t in enumerate(lineas) if _es_base(norm(t)) and IMPORTE.search(t)), 0)
        if j:
            lineas.insert(j - 1, "Concepto")
    fase, concepto, notas, base, total, tabla_base = 0, [], [], None, None, CERO
    for t in lineas:
        n = norm(t)
        if fase == 0:
            if n.startswith(("concepto", "descripcion", "detalle")):
                fase = 1
                resto = re.sub(r"^\W*(?:concepto|descripci[oó]n|detalle)\W*", "", t, flags=re.I)
                if resto and not norm(resto).startswith(("base", "importe", "total", "cantidad", "precio")):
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
        elif _es_base(n) and base is None:
            fase, base = 2, _ultimo(t)
        elif fase == 1:
            concepto.append(IMPORTE.sub("", t).strip())
        elif (m := re.match(r"(?:cuota\s+)?i\.?v\.?a\.?\s*\(?\s*(?:al\s+)?(\d+(?:[.,]\d+)?)\s*%", n)):
            valores = _importes(t)
            pct = int(round(float(m.group(1).replace(",", "."))))
            if pct and valores:
                f.ivas.append((pct, valores[0] if len(valores) > 1 else None, valores[-1]))
            else:
                notas.append(t)
        elif n.startswith(("retencion", "irpf")):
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
    pie = " ".join(t for t in lineas if (_es_base(norm(t)) or _es_total(norm(t))) and IMPORTE.search(t))
    f.moneda = next((m for patron, m in MONEDAS if re.search(patron, pie)), "EUR")
    if base is None and tabla_base:
        base = tabla_base
    f.base = base if base is not None else CERO
    f.ivas = [(p, f.base if b is None else b, c) for p, b, c in f.ivas]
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


# --- vía alternativa: facturas_manual.csv ---------------------------------------------------------

COLUMNAS_MANUAL = ("tipo", "fichero", "numero", "fecha", "tercero", "nif", "concepto", "base", "tipo_iva", "cuota_iva",
                   "retencion_pct", "retencion", "recargo", "suplidos", "total", "moneda", "rectificativa", "confirmada", "notas")
SI = {"si", "s", "1", "x", "true", "yes", "y", "ok"}


def _texto_csv(ruta):
    for cod in ("utf-8-sig", "cp1252"):
        try:
            return Path(ruta).read_text(cod)
        except UnicodeDecodeError:
            pass
    raise ValueError("codificación no reconocida")


def leer_manual(ruta, avisos):
    """Facturas pasadas a mano (por Claude o por el usuario). Solo se contabilizan las filas confirmadas."""
    ruta = Path(ruta)
    if not ruta.exists():
        return []
    lineas = [l for l in _texto_csv(ruta).splitlines() if l.strip() and not l.lstrip().startswith("#")]
    if not lineas:
        return []
    sep = max(";,\t", key=lineas[0].count)
    filas = list(csv.DictReader(lineas, delimiter=sep))
    grupos, orden = {}, []
    for n, fila in enumerate(filas, 2):
        d = {norm(k).replace(" ", "_"): (v or "").strip() for k, v in fila.items() if k}
        doc = f"{ruta.name} fila {n}"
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
