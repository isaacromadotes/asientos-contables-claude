"""Generadores de datos ficticios para los tests: PDFs con distintos diseños, plan, mapeos y extractos.

Todo es inventado. No hay ninguna factura ni dato real.
"""
import csv
import json
from decimal import Decimal
from pathlib import Path

import openpyxl
from reportlab.lib.pagesizes import A4
from reportlab.pdfgen import canvas


PLAN = [
    ("10000000", "Capital social"),
    ("11300000", "Reservas voluntarias"),
    ("17000001", "Deudas a largo plazo con entidades de crédito"),
    ("40000001", "Suministros Levante SL"),
    ("40000002", "Proveedores generales"),
    ("40000003", "Metales del Sur SL"),
    ("40000004", "Cloudsoft Inc"),
    ("40000005", "Steelworks Ltd"),
    ("41000001", "Acreedores varios"),
    ("43000001", "Comercial Iberica SA"),
    ("43000002", "Clientes generales"),
    ("47200021", "HP IVA soportado 21%"),
    ("47200010", "HP IVA soportado 10%"),
    ("47200090", "HP IVA soportado ISP e intracomunitario"),
    ("47300001", "HP retenciones y pagos a cuenta"),
    ("47510001", "HP acreedora retenciones IRPF profesionales 15%"),
    ("47700021", "HP IVA repercutido 21%"),
    ("47700010", "HP IVA repercutido 10%"),
    ("47700090", "HP IVA repercutido ISP e intracomunitario"),
    ("47700052", "HP IVA repercutido recargo de equivalencia"),
    ("52400001", "Deudas a corto plazo por arrendamiento financiero"),
    ("57200001", "Banco Santander c/c"),
    ("57200002", "BBVA c/c"),
    ("60000001", "Compras de mercaderias"),
    ("60000002", "Compras importaciones"),
    ("60800001", "Devoluciones de compras"),
    ("62100001", "Arrendamientos y canones"),
    ("62200001", "Reparaciones y conservacion"),
    ("62300001", "Servicios de profesionales independientes"),
    ("62600001", "Servicios bancarios y similares"),
    ("62800001", "Suministros - electricidad"),
    ("62900001", "Otros servicios - software y licencias"),
    ("62900002", "Otros servicios - gastos varios"),
    ("66200001", "Intereses de deudas"),
    ("70000001", "Ventas de mercaderias"),
    ("70500001", "Prestaciones de servicios"),
    ("70800001", "Devoluciones de ventas"),
]

MAPEO = [
    ("NOMINA", "Pago", "64000001", "57200001", 10),
    ("COMISION", "Pago", "62600001", "57200001", 30),
    ("IBERDROLA|ENDESA", "Pago", "62800001", "57200001", 20),
]


def cif(letra, digitos):
    """CIF con dígito de control correcto a partir de la letra y 7 dígitos."""
    pares = sum(int(c) for c in digitos[1:7:2])
    impares = sum(sum(divmod(int(c) * 2, 10)) for c in digitos[0:7:2])
    control = (10 - (pares + impares) % 10) % 10
    return f"{letra}{digitos}{control}"


MI_NIF = cif("B", "2800000")
NIF_LEVANTE = cif("B", "4600001")
NIF_METALES = cif("B", "4100002")
NIF_CLIENTE = cif("A", "8765432")


def eur(x):
    return f"{Decimal(str(x)):,.2f}".replace(",", "#").replace(".", ",").replace("#", ".")


def escribe_pdf(ruta, paginas):
    """paginas: lista de páginas; cada página, lista de líneas. Una línea es un texto, None (hueco) o [(x, texto), ...]."""
    c = canvas.Canvas(str(ruta), pagesize=A4)
    for items in paginas:
        y = 800
        for it in items:
            if it is None:
                y -= 12
                continue
            if isinstance(it, str):
                it = [(50, it)]
            for x, t in it:
                c.drawString(x, y, t)
            y -= 14
        c.showPage()
    c.save()
    return ruta


def _importes(base, ivas, ret_pct=None, recargo=None):
    """Devuelve (lista de (tipo, base, cuota), retencion, total)."""
    base = Decimal(str(base))
    cuotas = [(t, Decimal(str(b)), (Decimal(str(b)) * t / 100).quantize(Decimal("0.01"))) for t, b in ivas]
    ret = (base * Decimal(ret_pct) / 100).quantize(Decimal("0.01")) if ret_pct else Decimal("0")
    rec = Decimal(str(recargo)) if recargo else Decimal("0")
    total = base + sum(c for *_, c in cuotas) + rec - ret
    return cuotas, ret, total


def eur_en(x):
    return f"{Decimal(str(x)):,.2f}"


def lineas_estandar(numero, fecha, emisor, nif_e, receptor, nif_r, concepto, base, tipo_iva=21, ret_pct=None, recargo=None,
                    rectificativa=False, notas=None, ivas=None, signo=1, en=False):
    fmt = eur_en if en else eur
    ivas = ivas if ivas is not None else ([] if tipo_iva is None else [(tipo_iva, base)])
    cuotas, ret, total = _importes(base, ivas, ret_pct, recargo)
    s = Decimal(signo)
    l = [f"{'FACTURA RECTIFICATIVA' if rectificativa else 'FACTURA'} nº {numero}", f"Fecha: {fecha}", None,
         [(50, "Emisor"), (320, "Receptor")], [(50, emisor), (320, receptor)],
         [(50, f"CIF: {nif_e}"), (320, f"CIF: {nif_r}")], None, "Concepto", concepto]
    l += (notas or []) + [None, f"Base imponible: {fmt(s * Decimal(str(base)))} €"]
    for t, b, c in cuotas:
        l.append(f"IVA ({t}%): {fmt(s * c)} €")
    if ret_pct:
        l.append(f"Retención IRPF ({ret_pct}%): -{fmt(abs(s) * ret)} €" if s > 0 else f"Retención IRPF ({ret_pct}%): {fmt(s * ret)} €")
    if recargo:
        l.append(f"Recargo de equivalencia: {fmt(s * Decimal(str(recargo)))} €")
    l.append(f"Total: {fmt(s * total)} €")
    return l, s * total


def fra_estandar(ruta, *args, **kw):
    """Diseño del dataset original: Emisor / Receptor en dos columnas y pie Base / IVA / Total."""
    l, total = lineas_estandar(*args, **kw)
    return escribe_pdf(ruta, [l]), total


def fra_libre(ruta, numero, fecha_texto, vencimiento, emisor, nif_e, receptor, nif_r, concepto, base, tipo_iva=21):
    """Sin «Emisor/Receptor»: «C.I.F.», «Facturar a», «I.V.A.», «Importe total» y vencimiento ANTES de la fecha."""
    cuotas, _, total = _importes(base, [(tipo_iva, base)])
    l = [emisor, f"C.I.F.: {nif_e}", "Calle Mayor 1, Valencia", None,
         f"Vencimiento: {vencimiento}", f"Factura nº {numero}", f"Fecha de emisión: {fecha_texto}", None,
         "Facturar a:", receptor, f"C.I.F.: {nif_r}", None,
         "Descripción", concepto, None,
         f"Base imponible: {eur(base)} €", f"I.V.A. {tipo_iva}%: {eur(cuotas[0][2])} €", f"Importe total: {eur(total)} €"]
    return escribe_pdf(ruta, [l]), total


def fra_tabla(ruta, numero, fecha, emisor, nif_e, receptor, nif_r, concepto, bases, etiqueta_total="Total a pagar"):
    """Tabla de base, tipo y cuota (varios tipos de IVA) y «Total a pagar»."""
    filas = [(b, t, (Decimal(str(b)) * t / 100).quantize(Decimal("0.01"))) for t, b in bases]
    total = sum(Decimal(str(b)) + c for b, _, c in filas)
    base = sum(Decimal(str(b)) for b, _, _ in filas)
    l = [f"Factura nº {numero}", f"Fecha factura: {fecha}   Vencimiento: 30/12/2026", None,
         f"Proveedor: {emisor}", f"NIF: {nif_e}", f"Cliente: {receptor}", f"NIF: {nif_r}", None,
         "Concepto", concepto, None,
         [(50, "Base imponible"), (200, "Tipo IVA"), (350, "Cuota IVA")]]
    for b, t, c in filas:
        l.append([(50, f"{eur(b)} €"), (200, f"{t}%"), (350, f"{eur(c)} €")])
    l.append(f"{etiqueta_total}: {eur(total)} €")
    return escribe_pdf(ruta, [l]), total, base


def libro(ruta, filas):
    wb = openpyxl.Workbook()
    ws = wb.active
    for f in filas:
        ws.append(list(f))
    wb.save(ruta)


def crea_datos(raiz, plan=None, apertura=None, mapeo=None, nif=MI_NIF):
    raiz = Path(raiz)
    for d in ("gastos", "ingresos", "extractos", "output"):
        (raiz / d).mkdir(parents=True, exist_ok=True)
    libro(raiz / "plan_cuentas.xlsx", [("Código cuenta", "Descripción", "Grupo", "Tipo")] +
          [(c, d, c[0], "") for c, d in (plan or PLAN)])
    libro(raiz / "mapeo_bancos.xlsx", [("Concepto bancario (regex)", "Tipo movimiento", "Cuenta contable", "Contrapartida sugerida", "Prioridad")]
          + list(mapeo or MAPEO))
    apertura = apertura if apertura is not None else [("57200001", "Banco Santander c/c", 5000, 0), ("10000000", "Capital social", 0, 5000)]
    libro(raiz / "sumas_saldos.xlsx", [("Código cuenta", "Descripción", "Debe acum.", "Haber acum.", "Saldo deudor", "Saldo acreedor")] +
          [(c, d, 0, 0, deb, hab) for c, d, deb, hab in apertura])
    if nif:
        (raiz / "empresa.json").write_text(json.dumps({"nif": nif, "nombre": "Tornillería Norte SL"}), "utf-8")
    return raiz


def extracto(ruta, filas, cab=("Fecha", "Concepto", "Importe", "Saldo"), sep=";"):
    with open(ruta, "w", encoding="utf-8", newline="") as f:
        w = csv.writer(f, delimiter=sep)
        w.writerow(cab)
        w.writerows(filas)
    return ruta


def salida_diario(salida):
    """Asientos del diario escrito: lista de {concepto, lineas[(cuenta, debe, haber)]}."""
    from comun import filas_excel, importe
    f = sorted(Path(salida).glob("asientos_*.xlsx"))[-1]  # el último período
    asientos = {}
    for r in filas_excel(f)[1:]:
        asientos.setdefault(r[1], {"concepto": r[5], "doc": r[6], "lineas": []})["lineas"].append((str(r[2]), importe(r[3]), importe(r[4])))
    return list(asientos.values())


def salida_log(salida):
    return sorted(Path(salida).glob("log_revision_*.md"))[-1].read_text("utf-8")


def avisos(log):
    """[(tipo, critico, linea)] del log escrito."""
    import re
    crit = log.split("## Avisos críticos")[1].split("## Informativos")[0]
    out = []
    for l in log.splitlines():
        m = re.match(r"\d+\. \*\*(\w+)\*\*", l)
        if m:
            out.append((m.group(1), l in crit, l))
    return out


def tipos_criticos(log):
    return {t for t, c, _ in avisos(log) if c}


def asiento_de(asientos, texto):
    cand = [a for a in asientos if texto in a["concepto"]]
    assert len(cand) == 1, f"{len(cand)} asientos con «{texto}»: {[a['concepto'] for a in asientos]}"
    return cand[0]


def saldos(asiento):
    """{cuenta: debe - haber}"""
    out = {}
    for c, d, h in asiento["lineas"]:
        out[c] = out.get(c, Decimal("0")) + d - h
    return out
