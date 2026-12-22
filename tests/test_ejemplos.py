"""Punto 25: la empresa ficticia del repositorio se lee entera y cuadra."""
import shutil
from decimal import Decimal

from conftest import RAIZ
from helpers import avisos, asiento_de, salida_diario, salida_log, saldos, tipos_criticos
from main import procesar

EJEMPLO = RAIZ / "ejemplos" / "empresa-ficticia"


def test_la_empresa_ficticia_se_contabiliza_entera(tmp_path):
    datos = tmp_path / "datos"
    shutil.copytree(EJEMPLO, datos)
    from datetime import date
    salida, _ = procesar(datos, tmp_path / "salida", date(2026, 10, 31))
    asientos, log = salida_diario(salida), salida_log(salida)
    assert len(asientos) == 11  # 6 facturas y 5 movimientos del banco
    assert all(sum(saldos(a).values()) == 0 for a in asientos)
    assert tipos_criticos(log) == {"MULTIPLE_IVA"}
    assert "SANTANDER: extracto 19.842,25 · contable 19.842,25 · cuadra" in log
    assert not {t for t, *_ in avisos(log)} & {"NO_PROCESADA", "NO_LEIDO", "CUENTA_GENERICA", "CUENTA_DUDOSA"}


def test_cada_diseno_de_factura_se_lee_bien(tmp_path):
    datos = tmp_path / "datos"
    shutil.copytree(EJEMPLO, datos)
    from datetime import date
    salida, _ = procesar(datos, tmp_path / "salida", date(2026, 10, 31))
    a = salida_diario(salida)
    assert saldos(asiento_de(a, "Fra. A-2026-118"))["40000001"] == Decimal("-2238.50")
    assert saldos(asiento_de(a, "Fra. E-5521"))["40000003"] == Decimal("-499.25")  # diseño libre, fecha en letra
    assert saldos(asiento_de(a, "Fra. D-0457"))["47200003"] == Decimal("4.80")  # IVA del 4 %
    assert saldos(asiento_de(a, "Fra. G-2026-0310"))["47510001"] == Decimal("-45.00")  # retención
    assert saldos(asiento_de(a, "Fra. V-2026-041"))["43000001"] == Decimal("2904.00")  # cliente por NIF
    assert saldos(asiento_de(a, "Fra. V-2026-R03"))["70800001"] == Decimal("150.00")  # abono
    assert (asiento_de(a, "Fra. E-5521")["lineas"][0][0]) == "62800001"


def test_el_ejemplo_no_incluye_resultados_ni_datos_reales():
    assert not (EJEMPLO / "output").exists()
    nombres = {p.name for p in EJEMPLO.rglob("*") if p.is_file()}
    assert "empresa.json" in nombres and not any(n.startswith("registro_") for n in nombres)
