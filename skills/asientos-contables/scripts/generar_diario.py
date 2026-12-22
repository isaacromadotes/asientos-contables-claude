"""Escribe el diario y la trazabilidad en Excel. Se niega a escribir si algo no cuadra."""
from openpyxl import Workbook
from openpyxl.styles import Font, PatternFill
from openpyxl.utils import get_column_letter

ROJO = Font(color="C00000")
CAB = PatternFill("solid", fgColor="DDE6F0")


def _hoja(ws, cabecera, anchos):
    ws.append(cabecera)
    for i, w in enumerate(anchos, 1):
        ws.cell(1, i).font = Font(bold=True)
        ws.cell(1, i).fill = CAB
        ws.column_dimensions[get_column_letter(i)].width = w
    ws.freeze_panes = "A2"


def _texto(celda):
    """Fuerza que un texto que empieza por «=» (u otro símbolo de fórmula) se guarde como texto y no como fórmula de Excel."""
    if isinstance(celda.value, str) and celda.value.startswith(("=", "+", "-", "@")):
        celda.data_type = "s"


def comprobar(asientos, plan):
    for a in asientos:
        if a.descuadre or not a.lineas:
            raise SystemExit(f"Asiento descuadrado ({a.descuadre}): {a.concepto}")
        fuera = [c for c, *_ in a.lineas if c not in plan]
        if fuera:
            raise SystemExit(f"Cuentas fuera del plan {fuera}: {a.concepto}")


def escribir_diario(ruta, asientos):
    wb = Workbook()
    ws = wb.active
    ws.title = "Diario"
    _hoja(ws, ["Fecha", "Nº asiento", "Cuenta", "Debe", "Haber", "Concepto", "Documento origen", "Hash"], [12, 11, 12, 13, 13, 62, 24, 68])
    for n, a in enumerate(asientos, 1):
        for cuenta, d, h in a.lineas:
            ws.append([a.fecha, n, cuenta, float(d), float(h), a.concepto, a.doc, a.hash])
            fila = ws[ws.max_row]
            for c in fila:
                _texto(c)
            fila[0].number_format = "DD/MM/YYYY"
            fila[3].number_format = fila[4].number_format = "#,##0.00"
            if a.dudoso:
                for c in fila:
                    c.font = ROJO
    wb.save(ruta)


def escribir_trazabilidad(ruta, asientos):
    wb = Workbook()
    ws = wb.active
    ws.title = "Trazabilidad"
    _hoja(ws, ["Nº asiento", "Fecha", "Documento", "Fichero o banco", "Importe", "Requiere revisión", "SHA-256"], [11, 12, 24, 44, 13, 18, 68])
    for n, a in enumerate(asientos, 1):
        ws.append([n, a.fecha, a.doc, a.origen, float(sum(d for _, d, _ in a.lineas)), "Sí" if a.dudoso else "", a.hash])
        for c in ws[ws.max_row]:
            _texto(c)
        ws.cell(ws.max_row, 2).number_format = "DD/MM/YYYY"
        ws.cell(ws.max_row, 5).number_format = "#,##0.00"
    wb.save(ruta)
