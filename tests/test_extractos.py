"""Punto 13: extractos con Cargo/Abono, sin saldo, en orden inverso y con dos cuentas del mismo banco."""
from decimal import Decimal

from helpers import *  # noqa: F401,F403
from main import procesar

D = Decimal


def ejecuta(d, cierre=None):
    salida, _ = procesar(d, d / "output", cierre)
    return salida_diario(salida), salida_log(salida)


def test_13_columnas_cargo_y_abono(tmp_path):
    d = crea_datos(tmp_path)
    extracto(d / "extractos" / "santander_oct.csv",
             [("01/10/2026", "COMISION MANT", "5,00", "", "4995,00"), ("02/10/2026", "COBRO VARIOS", "", "100,00", "5095,00")],
             cab=("Fecha", "Concepto", "Cargo", "Abono", "Saldo"))
    a, log = ejecuta(d)
    com = asiento_de(a, "COMISION")
    assert saldos(com) == {"57200001": D("-5.00"), "62600001": D("5.00")}
    assert "SALDO_EXTRACTO" not in {t for t, *_ in avisos(log)}


def test_13_extracto_sin_columna_de_saldo(tmp_path):
    d = crea_datos(tmp_path)
    extracto(d / "extractos" / "santander_oct.csv", [("01/10/2026", "COMISION MANT", "-5,00")], cab=("Fecha", "Concepto", "Importe"))
    a, log = ejecuta(d)
    assert saldos(asiento_de(a, "COMISION"))["62600001"] == D("5.00")
    assert "sin saldo" in log.lower()


def test_13_orden_de_mas_nuevo_a_mas_antiguo_no_da_falsas_alarmas(tmp_path):
    d = crea_datos(tmp_path, apertura=[("57200001", "Banco Santander c/c", 5005, 0), ("10000000", "Capital social", 0, 5005)])
    extracto(d / "extractos" / "santander_oct.csv",
             [("03/10/2026", "COMISION C", "-3,00", "4995,00"), ("02/10/2026", "COMISION B", "-2,00", "4998,00"),
              ("01/10/2026", "COMISION A", "-5,00", "5000,00")], cab=("Fecha", "Concepto", "Importe", "Saldo"))
    a, log = ejecuta(d)
    assert "SALDO_EXTRACTO" not in {t for t, *_ in avisos(log)}
    assert "cuadra" in log and "DIFERENCIA" not in log


PLAN_DOS = PLAN + [("57200003", "Banco Santander c/c nóminas")]


def test_13_dos_cuentas_del_mismo_banco_se_distinguen_por_el_nombre(tmp_path):
    d = crea_datos(tmp_path, plan=PLAN_DOS, apertura=[("57200001", "Banco Santander c/c", 5000, 0), ("57200003", "Banco Santander c/c nóminas", 1000, 0), ("10000000", "Capital", 0, 6000)])
    extracto(d / "extractos" / "santander_nominas_oct.csv", [("01/10/2026", "COMISION MANT", "-5,00", "995,00")])
    a, log = ejecuta(d)
    assert "57200003" in saldos(asiento_de(a, "COMISION")) and "57200001" not in saldos(asiento_de(a, "COMISION"))


def test_13_dos_cuentas_del_mismo_banco_ambiguas_se_avisan(tmp_path):
    d = crea_datos(tmp_path, plan=PLAN_DOS)
    extracto(d / "extractos" / "santander_oct.csv", [("01/10/2026", "COMISION MANT", "-5,00", "4995,00")])
    fra_estandar(d / "gastos" / "ok.pdf", "2026-002", "06/10/2026", "Suministros Levante SL", NIF_LEVANTE,
                 "Tornillería Norte SL", MI_NIF, "Reparación", "100.00")
    a, log = ejecuta(d)
    assert "BANCO_AMBIGUO" in tipos_criticos(log)
    assert not any("COMISION" in x["concepto"] for x in a)


def test_13_cuenta_por_iban_o_configuracion(tmp_path):
    d = crea_datos(tmp_path, plan=PLAN_DOS, apertura=[("57200001", "Banco Santander c/c", 5000, 0), ("57200003", "Banco Santander c/c nóminas", 1000, 0), ("10000000", "Capital", 0, 6000)])
    (d / "cuentas_bancos.csv").write_text("patron;cuenta\nES9121000418450200051332;57200003\n", "utf-8")
    p = extracto(d / "extractos" / "santander_oct.csv", [("01/10/2026", "COMISION MANT", "-5,00", "995,00")])
    p.write_text("Cuenta: ES91 2100 0418 4502 0005 1332\n" + p.read_text("utf-8"), "utf-8")
    a, log = ejecuta(d)
    assert "57200003" in saldos(asiento_de(a, "COMISION"))


def test_10_importe_ambiguo_en_un_extracto_es_aviso_critico(tmp_path):
    d = crea_datos(tmp_path)
    extracto(d / "extractos" / "santander_oct.csv", [("01/10/2026", "COMISION MANT", "-1,234", "3766,00"), ("02/10/2026", "COMISION B", "-5,00", "3761,00")])
    a, log = ejecuta(d)
    assert "IMPORTE_AMBIGUO" in tipos_criticos(log)
