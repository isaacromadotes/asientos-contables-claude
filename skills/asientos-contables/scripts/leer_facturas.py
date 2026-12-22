"""Extrae los datos de facturas en PDF. Si una página no tiene texto, usa OCR (Tesseract)."""
import csv
import io
import re
import shutil
import subprocess
import tempfile
from dataclasses import dataclass, field
from pathlib import Path

import pdfplumber

from comun import CERO, Aviso, fecha, importe, norm, redondea, zona
from duplicados import sha256

IMPORTE = re.compile(r"-?\s?\d{1,3}(?:\.\d{3})*(?:,\d{1,2})?\s*(?:€|EUR\b|USD\b|US\$|\$|GBP\b|£)|-?\s?\d+,\d{2}(?!\d)")
MONEDAS = ((r"USD|US\$|\$", "USD"), (r"GBP|£", "GBP"))
NIF = re.compile(r"(?:CIF|NIF|VAT)(?:\s*/\s*NIF)?\s*:?\s*([A-Z0-9][A-Z0-9\-]{6,})", re.I)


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
    escaneada: bool = False
    zona: str = "ES"
    moneda: str = "EUR"
    tasa: object = None  # unidades de divisa por euro
    total_divisa: object = None

    @property
    def texto(self):
        return norm(f"{self.concepto} {self.notas}")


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


def _partes(filas, lineas):
    """Devuelve ((nombre, nif) emisor, (nombre, nif) receptor)."""
    for i, f in enumerate(filas):
        rot = {norm(p["text"]).strip(":"): p["x0"] for p in f}
        if "emisor" in rot and "receptor" in rot:
            corte, cols = rot["receptor"] - 5, ([], [])
            for g in filas[i + 1:]:
                if norm(_txt(g)).startswith(("concepto", "base imponible")):
                    break
                for col, dentro in zip(cols, (lambda p: p["x0"] < corte, lambda p: p["x0"] >= corte)):
                    t = _txt([p for p in g if dentro(p)])
                    if t:
                        col.append(t)
            return tuple((c[0] if c else "", next((m.group(1) for t in c if (m := NIF.search(t))), "")) for c in cols)
    datos = {}
    rol = None
    for t in lineas:
        m = re.match(r"\s*(emisor|receptor|cliente|proveedor)\s*:\s*(.+)", t, re.I)
        if m:
            rol = "emisor" if m.group(1).lower() in ("emisor", "proveedor") else "receptor"
            datos[rol] = [re.sub(r"\s*\(.*", "", m.group(2)), ""]
        n = NIF.search(t)
        if n and rol and not datos[rol][1]:
            datos[rol][1] = n.group(1)
    return tuple(tuple(datos.get(r, ("", ""))) for r in ("emisor", "receptor"))


def leer_factura(ruta, tipo):
    filas, con_ocr = leer_filas(ruta)
    lineas = [_txt(f) for f in filas]
    f = Factura(tipo, Path(ruta).name, sha256(ruta))
    todo = "\n".join(lineas)

    for i, t in enumerate(lineas):
        # El OCR suele leer «nº» como «n*», «n?» o «n'»
        m = re.search(r"\b(?:n[º°o]|n[úu]m(?:ero)?|n(?=[^\w\s]))[^\w\s]{0,2}(?:\s+(\S+)|$)", t, re.I)
        if m and re.search(r"factura|abono|ticket|n[uú]m", t, re.I):
            siguiente = lineas[i + 1].split()[0] if i + 1 < len(lineas) else ""
            f.numero = next((x for x in (m.group(1) or "", siguiente) if re.search(r"\d", x)), "")
            if f.numero:
                break
    f.fecha = next((d for t in lineas if "fecha" in norm(t) and (d := fecha(t))), None) or fecha(todo)
    f.rectificativa = bool(re.search(r"rectificativa|nota de abono", norm(todo)))
    f.escaneada = con_ocr or "escanead" in norm(todo)
    emisor, receptor = _partes(filas, lineas)
    f.tercero, f.nif = emisor if tipo == "gasto" else receptor

    if not any(norm(t).startswith("concepto") for t in lineas):  # cabecera perdida en el OCR
        j = next((i for i, t in enumerate(lineas) if norm(t).startswith("base imponible") and IMPORTE.search(t)), 0)
        if j:
            lineas.insert(j - 1, "Concepto")
    fase, concepto, notas, base, total = 0, [], [], None, None
    for t in lineas:
        n = norm(t)
        if fase == 0:
            if n.startswith("concepto"):
                fase = 1
                resto = re.sub(r"^\W*concepto\W*", "", t, flags=re.I)
                if resto and not norm(resto).startswith(("base", "importe", "total")):
                    concepto.append(resto)
            continue
        m_multi = re.search(r"\((\d+)\s*%\)\s*:?\s*([\d.,]+)\s*€\W+IVA\s*([\d.,]+)", t)
        if m_multi:
            f.ivas.append((int(m_multi.group(1)), importe(m_multi.group(2)), importe(m_multi.group(3))))
            notas.append(t)
        elif n.startswith("base imponible") and base is None:
            fase, base = 2, _ultimo(t)
        elif fase == 1:
            concepto.append(IMPORTE.sub("", t).strip())
        elif (m := re.match(r"iva\s*\(?\s*(\d+)\s*%", n)):
            cuota = _ultimo(t)
            if int(m.group(1)) and cuota is not None:
                f.ivas.append((int(m.group(1)), None, cuota))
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
        elif n.startswith("total") and total is None:
            total = _ultimo(t)
        else:
            notas.append(t)

    f.concepto = " ".join(c for c in concepto if c)
    f.notas = " ".join(notas)
    f.zona = zona(f.nif)
    pie = " ".join(t for t in lineas if norm(t).startswith(("base imponible", "total")) and IMPORTE.search(t))
    f.moneda = next((m for patron, m in MONEDAS if re.search(patron, pie)), "EUR")
    f.base = base if base is not None else CERO
    f.ivas = [(p, f.base if b is None else b, c) for p, b, c in f.ivas]
    f.total_doc = total if total is not None else CERO
    f.total = f.base + sum((c for *_, c in f.ivas), CERO) + f.recargo + f.suplidos - f.retencion
    faltan = [k for k, v in (("número", f.numero), ("fecha", f.fecha), ("tercero", f.tercero),
                             ("base", base), ("total", total)) if v in (None, "")]
    if faltan:
        raise ValueError("no se pudo leer: " + ", ".join(faltan))
    return f


def leer_carpeta(carpeta, tipo, avisos):
    facturas = []
    for ruta in sorted(Path(carpeta).glob("*.pdf")):
        try:
            f = leer_factura(ruta, tipo)
        except Exception as e:  # un PDF ilegible no detiene el lote: queda como aviso crítico
            avisos.append(Aviso("NO_PROCESADA", ruta.name, f"No se ha contabilizado: {e}.", True))
            continue
        for pct, b, c in f.ivas:
            if abs(redondea(b * pct / 100) - c) > redondea("0.02"):
                avisos.append(Aviso("IVA_NO_CUADRA", f.numero, f"{f.tercero}: el {pct}% de {b} no da {c}.", True))
        facturas.append(f)
    return facturas
