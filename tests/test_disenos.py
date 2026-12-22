"""Segunda auditoría, punto 1: ocho diseños habituales de factura, todos ficticios.

Cada diseño se prueba como factura de gasto (el emisor es el proveedor) y como factura de venta (el emisor es
mi empresa y el proveedor del test pasa a ser el cliente). El signo | del enunciado separa columnas de una misma línea.
"""
from datetime import date
from decimal import Decimal

import pytest

from helpers import escribe_pdf

from leer_facturas import leer_factura

MI_NOMBRE, MI_NIF_D = "Mi Empresa Demo SL", "B65410011"
PROV, NIF_PROV = "Suministros Garcia SL", "B12345674"
D = Decimal


def diseno1(E, R):
    (en, ne), (rn, nr) = E, R
    return [en, f"CIF {ne} - C/ Mayor 1, Madrid", [(50, "FACTURA 2026/778"), (350, rn)], [(50, "Fecha: 05/10/2026"), (350, f"CIF {nr}")],
            None, [(50, "Descripción"), (250, "Cant."), (330, "Precio"), (420, "Importe")],
            [(50, "Tornillos M8"), (250, "10"), (330, "10,00"), (420, "100,00")], [(50, "Base imponible"), (420, "100,00")],
            [(50, "IVA 21%"), (420, "21,00")], [(50, "Total"), (420, "121,00")]]


def diseno2(E, R):
    (en, ne), (rn, nr) = E, R
    return [en, f"NIF: {ne}", "Nº Factura: F26-0099", "Fecha de emisión: 05/10/2026", None, "Facturar a:", rn, f"NIF: {nr}", None,
            [(50, "Concepto"), (420, "Importe")], [(50, "Tornillos M8"), (420, "100,00 €")], [(50, "Base imponible"), (420, "100,00 €")],
            [(50, "IVA 21%"), (420, "21,00 €")], [(50, "TOTAL FACTURA"), (420, "121,00 €")]]


def diseno3(E, R):
    (en, ne), (rn, nr) = E, R
    guion = f"{ne[0]}-{ne[1:]}" if ne[0].isalpha() else ne
    return [en, f"C.I.F. {guion}", [(50, "Factura: 2026/778"), (300, "Fecha: 05/10/2026")], f"Cliente: {rn}", f"N.I.F.: {nr}", None,
            [(50, "Descripción"), (250, "Cant."), (330, "Precio"), (420, "Importe")],
            [(50, "Tornillos M8"), (250, "10"), (330, "10,00"), (420, "100,00")], None,
            [(50, "Base Imponible"), (170, "% IVA"), (280, "Cuota IVA"), (400, "Total")],
            [(50, "100,00"), (170, "21,00"), (280, "21,00"), (400, "121,00 €")]]


def diseno4(E, R):
    (en, ne), (rn, nr) = E, R
    return [en, ne, [(50, "Número de factura"), (300, "Fecha")], [(50, "F26-0100"), (300, "05/10/2026")], None, rn, nr, None,
            [(50, "Descripción"), (420, "Importe")], [(50, "Tornillos M8"), (420, "100,00 €")], [(50, "Subtotal"), (420, "100,00 €")],
            [(50, "IVA (21,00%)"), (420, "21,00 €")], [(50, "Total"), (420, "121,00 €")]]


def diseno5(E, R):
    (en, ne), (rn, nr) = E, R
    return [[(50, "Factura"), (300, en)], [(50, "#F260101"), (300, ne)], [(50, "Fecha 05/10/2026"), (300, "Calle Mayor 1")],
            "Vencimiento 05/11/2026", None, rn, nr, None,
            [(50, "CONCEPTO"), (200, "PRECIO"), (290, "UNIDADES"), (380, "SUBTOTAL"), (480, "TOTAL")],
            [(50, "Tornillos M8"), (200, "10,00€"), (290, "10"), (380, "100,00€"), (480, "121,00€")],
            [(50, "BASE IMPONIBLE"), (420, "100,00€")], [(50, "IVA 21%"), (420, "21,00€")], [(50, "TOTAL"), (420, "121,00€")]]


def diseno6(E, R):
    (en, ne), (rn, nr) = E, R
    return [en, f"CIF: {ne}", "Factura núm. 101 de fecha 5 de octubre de 2026", f"Cliente: {rn} CIF: {nr}", None, "Detalle", "Tornillos M8 100,00 €",
            "Base imponible: 100,00 €", "I.V.A. 21%: 21,00 €", "Importe total: 121,00 €"]


def diseno7(E, R):
    (en, ne), (rn, nr) = E, R
    return [en, f"CIF: {ne}", "Factura nº 102", "Fecha: 05/10/2026", f"Cliente: {rn}", f"CIF: {nr}", None,
            [(50, "Concepto"), (420, "Importe")], [(50, "Tornillos M8"), (420, "110,00 €")], [(50, "Subtotal"), (420, "110,00 €")],
            [(50, "Descuento"), (420, "10,00 €")], [(50, "Base imponible"), (420, "100,00 €")], [(50, "IVA 21%"), (420, "21,00 €")],
            [(50, "Total"), (420, "121,00 €")]]


def diseno8(E, R):
    (en, ne), (rn, nr) = E, R
    return [en, f"NIF: {ne}", "Factura nº 103", "Fecha: 05/10/2026", f"Cliente: {rn}", f"CIF: {nr}", None,
            [(50, "Concepto"), (420, "Importe")], [(50, "Honorarios asesoria"), (420, "100,00 €")], [(50, "Base imponible"), (420, "100,00 €")],
            [(50, "IVA 21%"), (420, "21,00 €")], [(50, "I.R.P.F. 15%"), (420, "-15,00 €")], [(50, "Total a pagar"), (420, "106,00 €")]]


DISENOS = [(1, diseno1, "2026/778"), (2, diseno2, "F26-0099"), (3, diseno3, "2026/778"), (4, diseno4, "F26-0100"),
           (5, diseno5, "F260101"), (6, diseno6, "101"), (7, diseno7, "102"), (8, diseno8, "103")]


def contraparte(n):
    return ("Ana Perez Ruiz", "12345678Z") if n == 8 else (PROV, NIF_PROV)


def lee(tmp_path, n, fn, tipo):
    otro, mio = contraparte(n), (MI_NOMBRE, MI_NIF_D)
    E, R = (otro, mio) if tipo == "gasto" else (mio, otro)
    ruta = escribe_pdf(tmp_path / f"d{n}.pdf", [fn(E, R)])
    return leer_factura(ruta, tipo, MI_NIF_D)


@pytest.mark.parametrize("tipo", ["gasto", "ingreso"])
@pytest.mark.parametrize("n,fn,numero", DISENOS, ids=[f"diseno{n}" for n, *_ in DISENOS])
def test_01_lee_el_diseno(tmp_path, n, fn, numero, tipo):
    f = lee(tmp_path, n, fn, tipo)
    nombre, nif = contraparte(n)
    assert (f.numero, f.fecha, f.tercero, f.nif) == (numero, date(2026, 10, 5), nombre, nif)
    assert f.base == D("100")
    assert [(p, b, c) for p, b, c in f.ivas] == [(21, D("100"), D("21"))]
    assert f.total_doc == (D("106") if n == 8 else D("121"))
    assert f.retencion == (D("15") if n == 8 else D("0"))
    assert f.total == f.total_doc, "base + IVA - retención debe coincidir con el total impreso"


def test_02_el_prefijo_del_numero_no_se_confunde_con_la_etiqueta(tmp_path):
    """«Nota de abono nº» en una línea y «ABONO-2026-09» debajo: el número es el código entero."""
    lineas = ["FACTURA RECTIFICATIVA / NOTA DE ABONO nº", "ABONO-2026-09", "Fecha: 05/10/2026", None, [(50, "Emisor"), (320, "Receptor")],
              [(50, PROV), (320, MI_NOMBRE)], [(50, f"CIF: {NIF_PROV}"), (320, f"CIF: {MI_NIF_D}")], None, "Concepto", "Devolucion de tornillos",
              "Base imponible -100,00 €", "IVA (21%) -21,00 €", "TOTAL FACTURA -121,00 €"]
    f = leer_factura(escribe_pdf(tmp_path / "abono.pdf", [lineas]), "gasto", MI_NIF_D)
    assert f.numero == "ABONO-2026-09"
