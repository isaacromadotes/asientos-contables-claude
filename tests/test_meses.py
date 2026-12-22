"""Bloque 3: cierre y arrastre de pendientes entre meses (puntos 14 y 15)."""
import json
from decimal import Decimal

from helpers import *  # noqa: F401,F403
from main import procesar

D = Decimal


def ejecuta(d, cierre=None):
    salida, _ = procesar(d, d / "output", cierre)
    return salida_diario(salida), salida_log(salida)


def fra(d, nombre, numero, fecha, base="1000.00"):
    fra_estandar(d / "gastos" / nombre, numero, fecha, "Suministros Levante SL", NIF_LEVANTE, "Tornillería Norte SL", MI_NIF, "Reparación de la prensa", base)


def test_14_el_cierre_deja_fuera_lo_posterior_y_lo_avisa(tmp_path):
    from datetime import date
    d = crea_datos(tmp_path)
    fra(d, "oct.pdf", "2026-001", "05/10/2026")
    fra(d, "nov.pdf", "2026-002", "03/11/2026")
    a, log = ejecuta(d, date(2026, 10, 31))
    assert [x["doc"] for x in a] == ["2026-001"]
    assert any(t == "POSTERIOR_AL_CIERRE" and "2026-002" in l for t, c, l in avisos(log))
    # el mes siguiente sí contabiliza la de noviembre, que no quedó registrada
    a2, log2 = ejecuta(d, date(2026, 11, 30))
    assert "2026-002" in [x["doc"] for x in a2]
    assert not any(t == "YA_CONTABILIZADA" and "2026-002" in l for t, c, l in avisos(log2))


def test_14_movimientos_posteriores_al_cierre_tambien_quedan_fuera(tmp_path):
    from datetime import date
    d = crea_datos(tmp_path)
    extracto(d / "extractos" / "santander_oct.csv", [("30/10/2026", "COMISION MANT", "-5,00", "4995,00"), ("03/11/2026", "COMISION B", "-6,00", "4989,00")])
    a, log = ejecuta(d, date(2026, 10, 31))
    assert [x["concepto"] for x in a] == ["COMISION MANT"]
    assert "POSTERIOR_AL_CIERRE" in {t for t, *_ in avisos(log)}


def test_15_la_factura_pendiente_de_octubre_se_reconoce_al_pagarla_en_noviembre(tmp_path):
    from datetime import date
    d = crea_datos(tmp_path)
    fra(d, "oct.pdf", "2026-001", "05/10/2026")
    ejecuta(d, date(2026, 10, 31))
    assert (d / "output" / "pendientes.json").exists()
    # mes 2: carpetas nuevas, solo el pago
    (d / "gastos" / "oct.pdf").unlink()
    extracto(d / "extractos" / "santander_nov.csv", [("10/11/2026", "TRANSFERENCIA Suministros Levante fra 2026-001", "-1.210,00", "3790,00")])
    a, log = ejecuta(d, date(2026, 11, 30))
    pago = asiento_de(a, "TRANSFERENCIA")
    assert saldos(pago) == {"40000001": D("1210.00"), "57200001": D("-1210.00")}
    tipos = {t for t, *_ in avisos(log)}
    assert "PAGO_SIN_FACTURA" not in tipos and "PENDIENTE_PAGO" not in tipos


def test_15_lo_pendiente_no_se_duplica_con_sumas_y_saldos(tmp_path):
    from datetime import date
    d = crea_datos(tmp_path)
    fra(d, "oct.pdf", "2026-001", "05/10/2026")
    ejecuta(d, date(2026, 10, 31))
    (d / "gastos" / "oct.pdf").unlink()
    # sumas y saldos de noviembre: ya trae la factura de octubre como saldo del proveedor
    d2 = crea_datos(d, apertura=[("57200001", "Banco Santander c/c", 3790, 0), ("40000001", "Suministros Levante SL fra 2026-001", 0, 1210), ("10000000", "Capital", 0, 2580)])
    extracto(d / "extractos" / "santander_nov.csv", [("10/11/2026", "TRANSFERENCIA Suministros Levante fra 2026-001", "-1.210,00", "2580,00")])
    a, log = ejecuta(d, date(2026, 11, 30))
    assert saldos(asiento_de(a, "TRANSFERENCIA"))["40000001"] == D("1210.00")
    tipos = {t for t, *_ in avisos(log)}
    assert not tipos & {"EXCESO", "PAGO_SIN_FACTURA", "APERTURA_DUPLICADA", "PAGO_AGRUPADO"}
    assert "PENDIENTE_PAGO" not in tipos  # una sola partida, y está pagada


def test_15_relanzar_el_mismo_mes_no_cambia_los_pendientes(tmp_path):
    from datetime import date
    d = crea_datos(tmp_path)
    fra(d, "oct.pdf", "2026-001", "05/10/2026")
    ejecuta(d, date(2026, 10, 31))
    primero = (d / "output" / "pendientes.json").read_text("utf-8")
    ejecuta(d, date(2026, 10, 31))
    assert (d / "output" / "pendientes.json").read_text("utf-8") == primero
    assert json.loads(primero)["2026-10"][0]["numero"] == "2026-001"
