"""Tercera ronda: luz con alquiler de equipos, porcentaje antes del nombre del impuesto, «Neto» e «Invoice number»."""
from datetime import date
from decimal import Decimal

import pytest

from conftest import RAIZ  # noqa: F401
from helpers import *  # noqa: F401,F403
from leer_facturas import leer_factura
from main import procesar

D = Decimal


def ejecuta(d):
    salida, _ = procesar(d, d / "output", None)
    return salida_diario(salida), salida_log(salida)


def gasto(d, concepto, base="1000.00", emisor="Suministros Levante SL", nif_e=NIF_LEVANTE):
    fra_estandar(d / "gastos" / "g.pdf", "2026-001", "05/10/2026", emisor, nif_e, "Tornillería Norte SL", MI_NIF, concepto, base)


# --- 1. luz con alquiler de equipos -----------------------------------------------------------------

@pytest.mark.parametrize("concepto", [
    "Suministro eléctrico y alquiler de contador",
    "Energía consumida y alquiler de equipos de medida",
    "Factura de luz. Alquiler contador",
    "Suministro de energía eléctrica. Alquiler de equipos",
    "Electricidad: término de potencia y alquiler de equipos",
])
def test_luz_con_alquiler_de_equipos_va_a_la_628(tmp_path, concepto):
    d = crea_datos(tmp_path)
    gasto(d, concepto)
    a, _ = ejecuta(d)
    cuentas = saldos(a[0])
    assert cuentas.get("62800001") == D("1000.00") and "62100001" not in cuentas


@pytest.mark.parametrize("concepto", ["Alquiler de contador", "Alquiler de equipos de medida", "Alquiler del local de octubre"])
def test_un_alquiler_solo_sigue_en_la_621(tmp_path, concepto):
    d = crea_datos(tmp_path)
    gasto(d, concepto)
    a, _ = ejecuta(d)
    cuentas = saldos(a[0])
    assert cuentas.get("62100001") == D("1000.00") and "62800001" not in cuentas


# --- 2 y 3. formatos de pie y de cabecera ---------------------------------------------------------

def lee(tmp_path, lineas, nombre="x.pdf"):
    cab = ["Ana Perez Ruiz", "NIF: 12345678Z", "Fecha: 05/10/2026", "Cliente: Mi Empresa Demo SL", "CIF: B65410011", None, "Concepto", "Honorarios asesoria", None]
    return leer_factura(escribe_pdf(tmp_path / nombre, [cab[:2] + [lineas[0]] + cab[2:] + lineas[1:]]), "gasto", "B65410011")


def test_porcentaje_antes_del_nombre_del_impuesto(tmp_path):
    f = lee(tmp_path, ["Factura nº 103", "Base imponible 100,00 €", "21% IVA 21,00 €", "-15% IRPF -15,00 €", "Total 106,00 €"])
    assert [(p, b, c) for p, b, c in f.ivas] == [(21, D("100"), D("21"))]
    assert (f.retencion, f.ret_pct, f.total_doc, f.total) == (D("15"), 15, D("106"), D("106"))


def test_porcentaje_antes_sin_simbolo_de_moneda(tmp_path):
    f = lee(tmp_path, ["Factura nº 103", "Base imponible 100,00", "21% IVA 21,00", "-15% IRPF -15,00", "Total 106,00"])
    assert (f.ivas[0][0], f.ivas[0][2], f.retencion, f.total) == (21, D("21"), D("15"), D("106"))


@pytest.mark.parametrize("etiqueta", ["Neto", "Importe neto"])
def test_neto_es_la_base(tmp_path, etiqueta):
    f = lee(tmp_path, ["Factura nº 104", f"{etiqueta} 100,00 €", "IVA 21% 21,00 €", "Total 121,00 €"])
    assert (f.base, f.total_doc, f.total) == (D("100"), D("121"), D("121"))


def test_neto_a_pagar_no_es_la_base(tmp_path):
    f = lee(tmp_path, ["Factura nº 105", "Base imponible 100,00 €", "IVA 21% 21,00 €", "I.R.P.F. 15% -15,00 €", "Neto a pagar 106,00 €"])
    assert (f.base, f.retencion, f.total_doc) == (D("100"), D("15"), D("106"))


@pytest.mark.parametrize("linea", ["Invoice number: INV-2026-5", "Invoice number INV-2026-5", "Invoice No. INV-2026-5"])
def test_invoice_number_es_el_numero(tmp_path, linea):
    f = lee(tmp_path, [linea, "Base imponible 100,00 €", "IVA 21% 21,00 €", "Total 121,00 €"])
    assert f.numero == "INV-2026-5"


def test_invoice_number_como_cabecera_de_columna(tmp_path):
    cab = ["Ana Perez Ruiz", "NIF: 12345678Z", [(50, "Invoice number"), (300, "Fecha")], [(50, "INV-77"), (300, "05/10/2026")],
           "Cliente: Mi Empresa Demo SL", "CIF: B65410011", None, "Concepto", "Honorarios asesoria", None,
           "Base imponible 100,00 €", "IVA 21% 21,00 €", "Total 121,00 €"]
    f = leer_factura(escribe_pdf(tmp_path / "c.pdf", [cab]), "gasto", "B65410011")
    assert (f.numero, f.fecha) == ("INV-77", date(2026, 10, 5))


# --- 4. README ------------------------------------------------------------------------------------

def test_readme_dice_que_no_lee_todos_los_diseños():
    texto = (RAIZ / "README.md").read_text("utf-8")
    seccion = texto.split("## Lo que no hace")[1].split("\n## ")[0]
    assert ("No lee todos los diseños de factura. Las que no entiende las aparta con un aviso y puedes pasarlas a facturas_manual.csv") in seccion
