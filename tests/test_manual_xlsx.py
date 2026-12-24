"""facturas_manual guardado desde Excel: se lee en .xlsx y nada queda sin leer en silencio."""
from datetime import datetime
from decimal import Decimal

import openpyxl
import pytest

from helpers import *  # noqa: F401,F403
from main import procesar

D = Decimal
CAB = ("tipo;fichero;numero;fecha;tercero;nif;concepto;base;tipo_iva;cuota_iva;retencion_pct;retencion;recargo;suplidos;"
       "total;moneda;rectificativa;confirmada;notas").split(";")
ESPERADO = {"62200001": D("1000.00"), "47200021": D("210.00"), "40000001": D("-1210.00")}


def fila(**kw):
    d = dict(tipo="gasto", fichero="x.pdf", numero="M-1", fecha=datetime(2026, 10, 5), tercero="Suministros Levante SL", nif=NIF_LEVANTE,
             concepto="Reparación de la prensa", base=1000, tipo_iva=21, cuota_iva=210, total=1210, moneda="EUR", rectificativa="no", confirmada="sí")
    d.update(kw)
    return [d.get(c) for c in CAB]


def excel(d, *filas, nombre="facturas_manual.xlsx"):
    libro(d / nombre, [CAB, *filas])


def en_csv(d, *filas):
    lineas = [";".join("" if v is None else v.strftime("%d/%m/%Y") if isinstance(v, datetime) else str(v) for v in f) for f in filas]
    (d / "facturas_manual.csv").write_text("\n".join([";".join(CAB), *lineas]) + "\n", "utf-8")


def con_factura(d):
    fra_estandar(d / "gastos" / "ok.pdf", "2026-002", "06/10/2026", "Suministros Levante SL", NIF_LEVANTE,
                 "Tornillería Norte SL", MI_NIF, "Reparación", "100.00")


def ejecuta(d):
    salida, _ = procesar(d, d / "output", None)
    return salida_diario(salida), salida_log(salida)


def criticos(log, tipo):
    return " ".join(l for t, c, l in avisos(log) if c and t == tipo)


def test_excel_con_fechas_y_numeros(tmp_path):
    d = crea_datos(tmp_path)
    excel(d, ["# comentario de la plantilla"], fila())
    a, _ = ejecuta(d)
    assert [saldos(x) for x in a] == [ESPERADO]


def test_excel_con_todo_como_texto(tmp_path):
    d = crea_datos(tmp_path)
    excel(d, fila(fecha="05/10/2026", base="1.000,00", tipo_iva="21", cuota_iva="210,00", total="1.210,00"))
    assert saldos(ejecuta(d)[0][0]) == ESPERADO


def test_decimales_largos_de_excel_no_son_miles(tmp_path):
    d = crea_datos(tmp_path)
    excel(d, fila(base=1000.004, cuota_iva=210.001, total=1210.005 - 0.001))
    assert saldos(ejecuta(d)[0][0]) == ESPERADO


def test_iva_con_formato_de_porcentaje(tmp_path):
    d = crea_datos(tmp_path)
    excel(d, fila(tipo_iva=0.21))
    wb = openpyxl.load_workbook(d / "facturas_manual.xlsx")
    wb.active.cell(2, CAB.index("tipo_iva") + 1).number_format = "0%"
    wb.save(d / "facturas_manual.xlsx")
    assert saldos(ejecuta(d)[0][0]) == ESPERADO


@pytest.mark.parametrize("cambio, texto", [
    ({"tipo_iva": 0.21}, "porcentaje entero"),
    ({"numero": datetime(2026, 10, 1)}, "convertido en fecha"),
    ({"total": "=H2+J2"}, "fórmula sin calcular"),
])
def test_dato_dudoso_no_se_contabiliza_y_avisa(tmp_path, cambio, texto):
    d = crea_datos(tmp_path)
    con_factura(d)
    excel(d, fila(**cambio))
    a, log = ejecuta(d)
    assert [x["doc"] for x in a] == ["2026-002"]
    assert texto in criticos(log, "MANUAL_ERROR")


def test_excel_sin_confirmar_no_se_contabiliza(tmp_path):
    d = crea_datos(tmp_path)
    con_factura(d)
    excel(d, fila(confirmada=None))
    a, log = ejecuta(d)
    assert [x["doc"] for x in a] == ["2026-002"] and "MANUAL_SIN_CONFIRMAR" in tipos_criticos(log)


def test_con_csv_y_excel_manda_el_excel_y_avisa(tmp_path):
    d = crea_datos(tmp_path)
    en_csv(d, fila(confirmada=""))
    excel(d, fila())
    a, log = ejecuta(d)
    assert [saldos(x) for x in a] == [ESPERADO]  # no se suma dos veces
    assert "facturas_manual.csv NO se ha leído" in criticos(log, "NO_LEIDO")


@pytest.mark.parametrize("vacio", ["csv", "xlsx"])
def test_la_plantilla_vacia_no_estorba(tmp_path, vacio):
    d = crea_datos(tmp_path)
    (excel if vacio == "csv" else en_csv)(d, fila())
    (en_csv if vacio == "csv" else excel)(d)
    a, log = ejecuta(d)
    assert [saldos(x) for x in a] == [ESPERADO] and not criticos(log, "NO_LEIDO")


def test_dos_hojas_con_facturas_avisa(tmp_path):
    d = crea_datos(tmp_path)
    excel(d, fila())
    wb = openpyxl.load_workbook(d / "facturas_manual.xlsx")
    wb.copy_worksheet(wb.active).title = "Copia"
    wb.save(d / "facturas_manual.xlsx")
    a, log = ejecuta(d)
    assert [saldos(x) for x in a] == [ESPERADO] and "«Copia»" in criticos(log, "NO_LEIDO")


@pytest.mark.parametrize("nombre", ["facturas_manual.xls", "facturas_manual.ods", "facturas_manual (1).xlsx", "facturas_manual.xlsx"])
def test_lo_que_no_se_lee_se_avisa(tmp_path, nombre):
    d = crea_datos(tmp_path)
    con_factura(d)
    (d / nombre).write_bytes(b"no es un Excel")
    a, log = ejecuta(d)
    assert [x["doc"] for x in a] == ["2026-002"] and nombre in criticos(log, "NO_LEIDO")


def test_excel_sin_cabecera_reconocible_avisa(tmp_path):
    d = crea_datos(tmp_path)
    con_factura(d)
    libro(d / "facturas_manual.xlsx", [[";".join(CAB)], ["gasto;x.pdf;M-1"]])
    assert "fila de títulos" in criticos(ejecuta(d)[1], "NO_LEIDO")


def test_solo_un_manual_ilegible_lo_explica(tmp_path):
    d = crea_datos(tmp_path)
    (d / "facturas_manual.ods").write_bytes(b"x")
    with pytest.raises(SystemExit, match="facturas_manual.ods"):
        ejecuta(d)


def test_cuentas_bancos_y_tipos_cambio_en_excel_avisan(tmp_path):
    d = crea_datos(tmp_path)
    con_factura(d)
    for n in ("cuentas_bancos.xlsx", "tipos_cambio.xlsx"):
        libro(d / n, [("a", "b")])
    log = ejecuta(d)[1]
    assert all(f"{n}.csv" in criticos(log, "NO_LEIDO") for n in ("cuentas_bancos", "tipos_cambio"))


def test_fila_larga_en_csv_no_detiene_el_lote(tmp_path):
    d = crea_datos(tmp_path)
    en_csv(d, fila(concepto="Reparación de la prensa " + "x" * 300))
    assert saldos(ejecuta(d)[0][0]) == ESPERADO
