"""Caso base: facturas del formato previsto salen correctas y cuadradas."""
from decimal import Decimal

from helpers import *  # noqa: F401,F403
from main import procesar


def test_factura_estandar_cuadra(tmp_path):
    d = crea_datos(tmp_path)
    fra_estandar(d / "gastos" / "a.pdf", "2026-001", "05/10/2026", "Suministros Levante SL", NIF_LEVANTE,
                 "Tornillería Norte SL", MI_NIF, "Reparación de la prensa", "1000.00")
    salida, _ = procesar(d, d / "output", None)
    a = salida_diario(salida)
    assert len(a) == 1
    assert saldos(a[0]) == {"62200001": Decimal("1000.00"), "47200021": Decimal("210.00"), "40000001": Decimal("-1210.00")}
