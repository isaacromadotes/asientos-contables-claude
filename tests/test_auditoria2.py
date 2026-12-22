"""Segunda auditoría, puntos 2 a 6: avisos agrupados, saldo de bancos entre meses, plantilla AEAT, IVA intracomunitario y licencia."""
import shutil
from datetime import date
from decimal import Decimal

import openpyxl

from conftest import RAIZ
from helpers import *  # noqa: F401,F403
from main import procesar

D = Decimal
PLANT = RAIZ / "plantillas"
NIF_GAMMA, NIF_DELTA = cif("B", "4700003"), cif("B", "4800006")


def ejecuta(d, cierre=None):
    salida, _ = procesar(d, d / "output", cierre)
    return salida_diario(salida), salida_log(salida)


def gasto(d, nombre="g.pdf", numero="2026-001", fecha="05/10/2026", emisor="Suministros Levante SL", nif_e=NIF_LEVANTE,
          concepto="Reparación de la prensa", base="1000.00", **kw):
    fra_estandar(d / "gastos" / nombre, numero, fecha, emisor, nif_e, "Tornillería Norte SL", MI_NIF, concepto, base, **kw)


def de_tipo(log, tipo):
    return [(c, l) for t, c, l in avisos(log) if t == tipo]


# --- 2. avisos -----------------------------------------------------------------------------------

def test_cuenta_generica_es_un_solo_aviso_con_proveedores_y_facturas(tmp_path):
    d = crea_datos(tmp_path)
    gasto(d, "a.pdf", numero="G-1", emisor="Nueva Empresa Gamma SL", nif_e=NIF_GAMMA)
    gasto(d, "b.pdf", numero="G-2", emisor="Nueva Empresa Gamma SL", nif_e=NIF_GAMMA, base="200.00")
    gasto(d, "c.pdf", numero="D-9", emisor="Talleres Delta SL", nif_e=NIF_DELTA, base="300.00")
    gasto(d, "d.pdf", numero="L-1", base="400.00")  # este proveedor sí tiene cuenta propia
    a, log = ejecuta(d)
    (critico, linea), = de_tipo(log, "CUENTA_GENERICA")
    assert critico
    for texto in ("Nueva Empresa Gamma SL", "G-1", "G-2", "Talleres Delta SL", "D-9", "40000002"):
        assert texto in linea
    assert "L-1" not in linea
    ws = openpyxl.load_workbook(next((d / "output").glob("asientos_*.xlsx"))).active
    rojas = {f[6].value for f in ws.iter_rows(min_row=2) if f[0].font.color and str(f[0].font.color.rgb).endswith("C00000")}
    assert rojas == {"G-1", "G-2", "D-9"}


def test_extracomunitario_poco_claro_da_un_solo_aviso(tmp_path):
    d = crea_datos(tmp_path)
    gasto(d, emisor="Steelworks Ltd", nif_e="US987654321", tipo_iva=None, concepto="Pedido 77")
    a, log = ejecuta(d)
    assert de_tipo(log, "EXTRACOM_DUDA") == []
    (critico, linea), = de_tipo(log, "IMPORTACION")
    assert critico and "servicio o un bien" in linea and "DUA" in linea


# --- 3. el saldo de los bancos pasa al mes siguiente ---------------------------------------------

def bancos(log):
    return log.split("## Bancos")[1].split("## Avisos")[0]


def mes1(tmp_path):
    d = crea_datos(tmp_path)
    extracto(d / "extractos" / "santander_oct.csv", [("10/10/2026", "COMISION MANT", "-10,00", "4990,00")])
    a, log = ejecuta(d, date(2026, 10, 31))
    assert "cuadra" in bancos(log)
    return d


def mes2(d, saldo="4890,00"):
    (d / "extractos" / "santander_oct.csv").unlink()
    extracto(d / "extractos" / "santander_nov.csv", [("10/11/2026", "COMISION NOV", "-100,00", saldo)])
    return ejecuta(d, date(2026, 11, 30))[1]


def test_el_banco_cuadra_en_el_mes_2_sin_tocar_sumas_y_saldos(tmp_path):
    d = mes1(tmp_path)
    log = mes2(d)
    assert "contable 4.890,00 · cuadra" in bancos(log)
    assert "contable 4.890,00 · cuadra" in bancos(ejecuta(d, date(2026, 11, 30))[1])  # relanzar no lo cuenta dos veces


def test_el_banco_cuadra_en_el_mes_3(tmp_path):
    d = mes1(tmp_path)
    mes2(d)
    (d / "extractos" / "santander_nov.csv").unlink()
    extracto(d / "extractos" / "santander_dic.csv", [("10/12/2026", "COMISION DIC", "-90,00", "4800,00")])
    assert "contable 4.800,00 · cuadra" in bancos(ejecuta(d, date(2026, 12, 31))[1])


def test_con_sumas_y_saldos_actualizado_no_se_cuenta_dos_veces(tmp_path):
    d = mes1(tmp_path)
    crea_datos(d, apertura=[("57200001", "Banco Santander c/c", 4990, 0), ("10000000", "Capital social", 0, 4990)])
    log = mes2(d)
    assert "contable 4.890,00 · cuadra" in bancos(log)
    assert de_tipo(log, "SALDO_BANCO_DIFIERE") == []


def test_sumas_y_saldos_cambiado_y_distinto_del_cierre_se_avisa(tmp_path):
    d = mes1(tmp_path)
    crea_datos(d, apertura=[("57200001", "Banco Santander c/c", 4000, 0), ("10000000", "Capital social", 0, 4000)])
    log = mes2(d, "3900,00")
    (critico, linea), = de_tipo(log, "SALDO_BANCO_DIFIERE")
    assert critico and "4.990,00" in linea and "4.000,00" in linea
    assert "contable 3.900,00 · cuadra" in bancos(log)


# --- 4. plantilla: cada regla contabiliza ----------------------------------------------------------

EJEMPLOS = {"NOMINA": "TRANSF NOMINA OCTUBRE", "SEG SOCIAL": "TGSS SEG SOCIAL", "IBERDROLA": "RECIBO IBERDROLA", "CANAL": "RECIBO AGUAS",
            "MOVISTAR": "RECIBO MOVISTAR", "AEAT": "AEAT HAC PUB MOD", "TRANSF.*CLIENTE": "TRANSFERENCIA CLIENTE", "COMISION": "COMISION MANT",
            "INTERES PRESTAMO": "INTERES PRESTAMO", "AMORT PRESTAMO": "CUOTA PRESTAMO"}


def prepara_plantilla(tmp_path, movimientos):
    for n in ("plan_cuentas", "mapeo_bancos", "sumas_saldos"):
        shutil.copy(PLANT / f"{n}.xlsx", tmp_path / f"{n}.xlsx")
    for c in ("gastos", "ingresos", "extractos"):
        (tmp_path / c).mkdir()
    extracto(tmp_path / "extractos" / "santander.csv", [(f"{i:02d}/10/2026", c, x, "") for i, (c, x) in enumerate(movimientos, 1)])


def test_cada_regla_de_la_plantilla_contabiliza_un_movimiento(tmp_path):
    reglas = [f for f in openpyxl.load_workbook(PLANT / "mapeo_bancos.xlsx").active.iter_rows(min_row=2, values_only=True) if f[0]]
    conceptos = [next(v for k, v in EJEMPLOS.items() if f[0].startswith(k)) for f in reglas]
    prepara_plantilla(tmp_path, [(c, "100,00" if f[1] == "Cobro" else "-100,00") for c, f in zip(conceptos, reglas)])
    a, log = ejecuta(tmp_path)
    assert sorted(x["concepto"] for x in a) == sorted(conceptos), log


def test_pago_a_la_aeat_sin_saber_el_impuesto_avisa(tmp_path):
    prepara_plantilla(tmp_path, [("AEAT PAGO IMPUESTOS", "-500,00")])
    a, log = ejecuta(tmp_path)
    assert saldos(a[0]) == {"47500001": D("500.00"), "57200001": D("-500.00")}
    (critico, linea), = de_tipo(log, "SIN_DESGLOSE")
    assert critico and "47510001" in linea


# --- 5. IVA intracomunitario -----------------------------------------------------------------------

def test_abono_de_proveedor_ue_revierte_el_iva_autorrepercutido(tmp_path):
    d = crea_datos(tmp_path)
    gasto(d, emisor="Stahl GmbH", nif_e="DE123456789", tipo_iva=None, rectificativa=True, signo=-1, concepto="Devolución de chapa")
    a, log = ejecuta(d)
    assert saldos(a[0]) == {"40000002": D("1000.00"), "60800001": D("-1000.00"), "47200090": D("-210.00"), "47700090": D("210.00")}
    (critico, linea), = de_tipo(log, "ISP_INTRACOM")
    assert critico and "revierte" in linea


def test_abono_de_servicio_extracomunitario_revierte_el_iva(tmp_path):
    d = crea_datos(tmp_path)
    gasto(d, emisor="Cloudsoft Inc", nif_e="US123456789", tipo_iva=None, rectificativa=True, signo=-1, concepto="Abono de suscripción de software cloud")
    a, log = ejecuta(d)
    assert saldos(a[0]) == {"40000004": D("1000.00"), "60800001": D("-1000.00"), "47200090": D("-210.00"), "47700090": D("210.00")}
    (critico, linea), = de_tipo(log, "ISP_EXTRACOM")
    assert critico and "revierte" in linea


def test_abono_extracomunitario_poco_claro_pregunta(tmp_path):
    d = crea_datos(tmp_path)
    gasto(d, emisor="Steelworks Ltd", nif_e="US987654321", tipo_iva=None, rectificativa=True, signo=-1, concepto="Pedido 77")
    a, log = ejecuta(d)
    assert "47200090" not in saldos(a[0])
    (critico, linea), = de_tipo(log, "IMPORTACION")
    assert critico and "servicio" in linea


def test_nif_europeo_sin_la_etiqueta_vat(tmp_path):
    d = crea_datos(tmp_path)
    for n, etiqueta in enumerate(("USt-IdNr. DE123456789", "DE123456789"), 1):
        lineas = [f"Factura nº DE-{n}", "Fecha: 05/10/2026", "Stahl GmbH", etiqueta, None, "Cliente: Tornillería Norte SL", f"CIF: {MI_NIF}", None,
                  "Concepto", "Chapa de acero", f"Base imponible: {n}00,00 €", f"Total: {n}00,00 €"]
        escribe_pdf(d / "gastos" / f"de{n}.pdf", [lineas])
    a, log = ejecuta(d)
    assert len(a) == 2 and all(saldos(x)["47700090"] < 0 for x in a)
    assert len(de_tipo(log, "ISP_INTRACOM")) == 2


def test_sin_nif_se_dice_que_no_se_ha_encontrado(tmp_path):
    d = crea_datos(tmp_path)
    gasto(d, nif_e="")
    a, log = ejecuta(d)
    (critico, linea), = de_tipo(log, "NIF_NO_ENCONTRADO")
    assert critico and "NIF no encontrado" in linea and "Suministros Levante SL" in linea
    assert de_tipo(log, "CIF_DIGITO_CONTROL") == []


# --- 6. licencia -------------------------------------------------------------------------------------

def test_license_es_solo_el_texto_mit():
    texto = (RAIZ / "LICENSE").read_text("utf-8").strip()
    assert texto.startswith("MIT License\n\nCopyright (c) 2026 Isaac Romà\n\nPermission is hereby granted")
    assert texto.endswith("DEALINGS IN THE\nSOFTWARE.")


def test_abono_de_isp_nacional_revierte_472_y_477_con_aviso(tmp_path):
    d = crea_datos(tmp_path)
    gasto(d, tipo_iva=None, rectificativa=True, signo=-1, concepto="Abono de mantenimiento de fachada. Inversión del sujeto pasivo (art. 84 LIVA)")
    a, log = ejecuta(d)
    assert saldos(a[0]) == {"40000001": D("1000.00"), "60800001": D("-1000.00"), "47200090": D("-210.00"), "47700090": D("210.00")}
    (critico, linea), = de_tipo(log, "ISP_NACIONAL")
    assert critico and "revierte" in linea


def test_abono_de_isp_nacional_con_iva_repercutido_no_toca_472_ni_477(tmp_path):
    d = crea_datos(tmp_path)
    gasto(d, rectificativa=True, signo=-1, concepto="Abono de mantenimiento. Inversión del sujeto pasivo")
    a, log = ejecuta(d)
    assert "47700090" not in saldos(a[0])
    assert de_tipo(log, "ISP_NACIONAL")
