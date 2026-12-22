"""Informe: cuatro diseños inventados DESPUÉS de cerrar el lector, probados a la primera sin tocar el código.

No son especificación: miden cuánto generaliza la lectura. Todos los datos son ficticios.
"""
from datetime import date
from decimal import Decimal

import pytest

from helpers import escribe_pdf
from test_disenos import MI_NIF_D, MI_NOMBRE, NIF_PROV, PROV

from leer_facturas import leer_factura

D = Decimal


def inventado_a(E, R):
    """«Fra. nº», fecha con guiones, bloque «Datos del cliente» y «Cuota IVA»."""
    (en, ne), (rn, nr) = E, R
    return [en, "Polígono Norte, nave 4", f"NIF {ne}", None, "Fra. nº A-2026/15", "Fecha factura: 05-10-2026", None,
            "Datos del cliente", rn, f"CIF/NIF: {nr}", None,
            [(50, "Concepto"), (250, "Unidades"), (330, "Precio unitario"), (450, "Importe")],
            [(50, "Tornillos M8"), (250, "10"), (330, "10,00"), (450, "100,00")], None,
            [(330, "Base"), (450, "100,00 €")], [(330, "Cuota IVA 21%"), (450, "21,00 €")], [(330, "TOTAL A PAGAR"), (450, "121,00 €")]]


def inventado_b(E, R):
    """Emisor y cliente en dos columnas sin ninguna etiqueta de rol."""
    (en, ne), (rn, nr) = E, R
    return [[(50, en), (330, rn)], [(50, f"CIF {ne}"), (330, f"CIF {nr}")], [(50, "Calle Mayor 1"), (330, "Avenida Sur 2")], None,
            [(50, "Factura Nº: 000123"), (330, "Fecha: 05/10/2026")], None,
            [(50, "Descripción"), (450, "Importe")], [(50, "Tornillos M8"), (450, "100,00 €")], None,
            [(330, "Base imponible"), (450, "100,00 €")], [(330, "IVA 21%"), (450, "21,00 €")], [(330, "Total factura"), (450, "121,00 €")]]


def inventado_c(E, R):
    """Pie horizontal: etiquetas en una fila y valores debajo."""
    (en, ne), (rn, nr) = E, R
    return [en, f"NIF: {ne}", "Factura 2026-045", "Fecha: 05/10/2026", f"Cliente: {rn}", f"NIF: {nr}", None,
            "Concepto", "Tornillos M8", None,
            [(50, "Total base"), (200, "Total IVA"), (380, "Total factura")],
            [(50, "100,00 €"), (200, "21,00 €"), (380, "121,00 €")]]


def inventado_d(E, R):
    """Mes abreviado, «Importe neto» y «Total IVA (21%)»."""
    (en, ne), (rn, nr) = E, R
    return [en, f"N.I.F. {ne}", "Número: FV-77", "Fecha: 05 oct 2026", None, f"Cliente: {rn}", f"N.I.F. {nr}", None,
            "Detalle", "Tornillos M8 100,00", None, "Importe neto 100,00", "Total IVA (21%) 21,00", "TOTAL EUR 121,00"]


INVENTADOS = [(inventado_a, "A-2026/15"), (inventado_b, "000123"), (inventado_c, "2026-045"), (inventado_d, "FV-77")]


# Resultado de la primera pasada: fallos conocidos, pendientes de arreglo
FALLOS = {
    ("inventado_c", "gasto"): "apartada: no lee base ni total en un pie horizontal", ("inventado_c", "ingreso"): "apartada: no lee base ni total",
    ("inventado_d", "gasto"): "apartada: no reconoce «Importe neto» ni «TOTAL EUR»", ("inventado_d", "ingreso"): "apartada: no reconoce «Importe neto»",
}
CASOS = [pytest.param(fn, numero, tipo, id=f"{fn.__name__}-{tipo}",
                      marks=[pytest.mark.xfail(reason=FALLOS[fn.__name__, tipo], strict=True)] if (fn.__name__, tipo) in FALLOS else [])
         for fn, numero in INVENTADOS for tipo in ("gasto", "ingreso")]


@pytest.mark.parametrize("fn,numero,tipo", CASOS)
def test_informe_diseno_inventado(tmp_path, fn, numero, tipo):
    otro, mio = (PROV, NIF_PROV), (MI_NOMBRE, MI_NIF_D)
    E, R = (otro, mio) if tipo == "gasto" else (mio, otro)
    f = leer_factura(escribe_pdf(tmp_path / "inv.pdf", [fn(E, R)]), tipo, MI_NIF_D)
    assert (f.numero, f.fecha, f.tercero, f.nif) == (numero, date(2026, 10, 5), PROV, NIF_PROV)
    assert [(p, b, c) for p, b, c in f.ivas] == [(21, D("100"), D("21"))]
    assert (f.base, f.total_doc, f.total) == (D("100"), D("121"), D("121"))


def test_nombre_dudoso_aparta_la_factura(tmp_path):
    """Dos líneas seguidas que podrían ser el nombre (la segunda es una dirección que el lector no reconoce): no se adivina."""
    E, R = (PROV, NIF_PROV), (MI_NOMBRE, MI_NIF_D)
    lineas = [PROV, "Parque Empresarial Norte", f"NIF {NIF_PROV}", None, "Fra. nº A-2026/15", "Fecha factura: 05-10-2026", None,
              "Datos del cliente", MI_NOMBRE, f"CIF/NIF: {MI_NIF_D}", None, "Concepto", "Tornillos M8 100,00", None,
              "Base 100,00 €", "Cuota IVA 21% 21,00 €", "TOTAL A PAGAR 121,00 €"]
    with pytest.raises(ValueError, match="tercero"):
        leer_factura(escribe_pdf(tmp_path / "dudosa.pdf", [lineas]), "gasto", MI_NIF_D)


@pytest.mark.parametrize("direccion", ["Polígono Norte, nave 4", "C/ Mayor 1, 46001 Valencia", "Avda. del Puerto 12", "Paseo de Gracia 5 planta 2"])
def test_una_direccion_no_es_el_nombre(tmp_path, direccion):
    lineas = [PROV, direccion, f"NIF {NIF_PROV}", None, "Fra. nº A-2026/15", "Fecha factura: 05-10-2026", None,
              "Datos del cliente", MI_NOMBRE, f"CIF/NIF: {MI_NIF_D}", None, "Concepto", "Tornillos M8 100,00", None,
              "Base 100,00 €", "Cuota IVA 21% 21,00 €", "TOTAL A PAGAR 121,00 €"]
    assert leer_factura(escribe_pdf(tmp_path / "dir.pdf", [lineas]), "gasto", MI_NIF_D).tercero == PROV
