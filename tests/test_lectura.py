"""Bloque 2 de la auditoría: lectura de facturas (puntos 7 a 12)."""
import json
from datetime import date
from decimal import Decimal

import pytest

import leer_facturas
from helpers import *  # noqa: F401,F403
from main import procesar

D = Decimal


def ejecuta(d, cierre=None):
    salida, _ = procesar(d, d / "output", cierre)
    return salida_diario(salida), salida_log(salida)


def test_07_el_vencimiento_no_es_la_fecha_de_factura(tmp_path):
    d = crea_datos(tmp_path)
    ruta = d / "gastos" / "libre.pdf"
    fra_libre(ruta, "L-77", "5 de octubre de 2026", "15/11/2026", "Suministros Levante SL", NIF_LEVANTE,
              "Tornillería Norte SL", MI_NIF, "Reparación de la prensa", "500.00")
    f = leer_facturas.leer_factura(ruta, "gasto", mi_nif=MI_NIF)
    assert f.fecha == date(2026, 10, 5)


def test_07_fecha_factura_y_vencimiento_en_la_misma_linea(tmp_path):
    d = crea_datos(tmp_path)
    ruta = d / "gastos" / "tabla.pdf"
    fra_tabla(ruta, "T-1", "05/10/2026", "Suministros Levante SL", NIF_LEVANTE, "Tornillería Norte SL", MI_NIF,
              "Reparación de la prensa", [(21, "1000.00")])
    assert leer_facturas.leer_factura(ruta, "gasto", mi_nif=MI_NIF).fecha == date(2026, 10, 5)


def test_08_diseno_sin_emisor_receptor_con_importe_total_y_cif(tmp_path):
    d = crea_datos(tmp_path)
    fra_libre(d / "gastos" / "libre.pdf", "L-77", "5 de octubre de 2026", "15/11/2026", "Suministros Levante SL", NIF_LEVANTE,
              "Tornillería Norte SL", MI_NIF, "Reparación de la prensa", "500.00")
    a, log = ejecuta(d)
    assert saldos(a[0]) == {"62200001": D("500.00"), "47200021": D("105.00"), "40000001": D("-605.00")}
    assert a[0]["concepto"].startswith("Fra. L-77 Suministros Levante")


def test_08_tabla_de_base_tipo_y_cuota_con_total_a_pagar(tmp_path):
    d = crea_datos(tmp_path)
    fra_tabla(d / "gastos" / "tabla.pdf", "T-1", "05/10/2026", "Suministros Levante SL", NIF_LEVANTE, "Tornillería Norte SL", MI_NIF,
              "Reparación de la prensa", [(21, "1000.00"), (10, "200.00")])
    a, log = ejecuta(d)
    s = saldos(a[0])
    assert s["47200021"] == D("210.00") and s["47200010"] == D("20.00") and s["40000001"] == D("-1430.00")
    assert "NO_PROCESADA" not in tipos_criticos(log)


def test_08_importes_en_formato_ingles_en_el_pdf(tmp_path):
    d = crea_datos(tmp_path)
    l, _ = lineas_estandar("E-1", "05/10/2026", "Suministros Levante SL", NIF_LEVANTE, "Tornillería Norte SL", MI_NIF,
                           "Reparación de la prensa", "1234.50", en=True)
    escribe_pdf(d / "gastos" / "en.pdf", [l])
    a, log = ejecuta(d)
    assert saldos(a[0])["62200001"] == D("1234.50") and "NO_PROCESADA" not in tipos_criticos(log)


def test_08_el_tercero_es_quien_no_es_mi_empresa(tmp_path):
    d = crea_datos(tmp_path)
    # Factura de venta cuyo diseño no etiqueta emisor/receptor: el cliente es el que no tiene mi NIF.
    fra_libre(d / "ingresos" / "libre.pdf", "V-9", "6 de octubre de 2026", "06/11/2026", "Tornillería Norte SL", MI_NIF,
              "Comercial Iberica SA", NIF_CLIENTE, "Servicio de mecanizado", "800.00")
    a, log = ejecuta(d)
    assert "43000001" in saldos(a[0])


def test_08_sin_nif_de_empresa_el_diseno_libre_no_se_adivina(tmp_path):
    d = crea_datos(tmp_path, nif=None)
    fra_libre(d / "gastos" / "libre.pdf", "L-77", "5 de octubre de 2026", "15/11/2026", "Suministros Levante SL", NIF_LEVANTE,
              "Tornillería Norte SL", MI_NIF, "Reparación", "500.00")
    fra_estandar(d / "gastos" / "ok.pdf", "2026-002", "06/10/2026", "Suministros Levante SL", NIF_LEVANTE,
                 "Tornillería Norte SL", MI_NIF, "Reparación", "100.00")
    a, log = ejecuta(d)
    assert [x["doc"] for x in a] == ["2026-002"]
    linea = next(l for t, c, l in avisos(log) if c and t == "NO_PROCESADA")
    assert "empresa.json" in linea


def csv_manual(d, filas, cab=None):
    cab = cab or "tipo;fichero;numero;fecha;tercero;nif;concepto;base;tipo_iva;cuota_iva;retencion_pct;retencion;recargo;suplidos;total;moneda;rectificativa;confirmada;notas"
    (d / "facturas_manual.csv").write_text("\n".join([cab] + filas) + "\n", "utf-8")


def test_09_via_manual_confirmada_se_contabiliza(tmp_path):
    d = crea_datos(tmp_path)
    escribe_pdf(d / "gastos" / "ilegible.pdf", [["esto no es una factura"]])
    csv_manual(d, ["gasto;ilegible.pdf;M-1;05/10/2026;Suministros Levante SL;" + NIF_LEVANTE +
                   ";Reparación de la prensa;1.000,00;21;210,00;;;;;1.210,00;EUR;no;sí;pasada a mano"])
    a, log = ejecuta(d)
    assert saldos(a[0]) == {"62200001": D("1000.00"), "47200021": D("210.00"), "40000001": D("-1210.00")}
    assert a[0]["concepto"].startswith("Fra. M-1")
    assert any(t == "NO_PROCESADA" and "ilegible.pdf" in l for t, c, l in avisos(log))


def test_09_via_manual_sin_confirmar_no_se_contabiliza(tmp_path):
    d = crea_datos(tmp_path)
    fra_estandar(d / "gastos" / "ok.pdf", "2026-002", "06/10/2026", "Suministros Levante SL", NIF_LEVANTE,
                 "Tornillería Norte SL", MI_NIF, "Reparación", "100.00")
    csv_manual(d, ["gasto;x.pdf;M-1;05/10/2026;Suministros Levante SL;" + NIF_LEVANTE + ";Reparación;1.000,00;21;210,00;;;;;1.210,00;EUR;no;;"])
    a, log = ejecuta(d)
    assert [x["doc"] for x in a] == ["2026-002"]
    assert "MANUAL_SIN_CONFIRMAR" in tipos_criticos(log)


def test_09_via_manual_con_total_que_no_cuadra_avisa(tmp_path):
    d = crea_datos(tmp_path)
    csv_manual(d, ["gasto;x.pdf;M-1;05/10/2026;Suministros Levante SL;" + NIF_LEVANTE + ";Reparación;1.000,00;21;210,00;;;;;1.300,00;EUR;no;sí;"])
    a, log = ejecuta(d)
    assert "TOTAL_NO_CUADRA" in tipos_criticos(log)


def test_11_avisa_de_cada_archivo_no_leido(tmp_path):
    d = crea_datos(tmp_path)
    fra_estandar(d / "gastos" / "MAYUS.PDF", "2026-003", "06/10/2026", "Suministros Levante SL", NIF_LEVANTE,
                 "Tornillería Norte SL", MI_NIF, "Reparación", "100.00")
    (d / "gastos" / "tabla.xlsx").write_bytes(b"x")
    (d / "gastos" / "foto.jpg").write_bytes(b"x")
    (d / "gastos" / "viejas").mkdir()
    (d / "gastos" / "desktop.ini").write_text("x")  # basura del sistema: no molesta
    extracto(d / "extractos" / "santander.xlsx", [])
    a, log = ejecuta(d)
    assert [x["doc"] for x in a] == ["2026-003"]  # el .PDF en mayúsculas sí se lee
    noleidos = " ".join(l for t, c, l in avisos(log) if t == "NO_LEIDO")
    for nombre in ("tabla.xlsx", "foto.jpg", "viejas", "santander.xlsx"):
        assert nombre in noleidos
    assert "desktop.ini" not in noleidos
    assert "NO_LEIDO" in tipos_criticos(log)


def test_11_pdf_con_varias_facturas_no_se_contabiliza(tmp_path):
    d = crea_datos(tmp_path)
    l1, _ = lineas_estandar("2026-010", "05/10/2026", "Suministros Levante SL", NIF_LEVANTE, "Tornillería Norte SL", MI_NIF, "Reparación", "100.00")
    l2, _ = lineas_estandar("2026-011", "06/10/2026", "Suministros Levante SL", NIF_LEVANTE, "Tornillería Norte SL", MI_NIF, "Reparación", "200.00")
    escribe_pdf(d / "gastos" / "lote.pdf", [l1, l2])
    fra_estandar(d / "gastos" / "ok.pdf", "2026-012", "07/10/2026", "Suministros Levante SL", NIF_LEVANTE,
                 "Tornillería Norte SL", MI_NIF, "Reparación", "50.00")
    a, log = ejecuta(d)
    assert [x["doc"] for x in a] == ["2026-012"]
    assert "VARIAS_FACTURAS" in tipos_criticos(log)


def test_12_si_no_se_lee_nada_se_explica_cada_documento(tmp_path):
    d = crea_datos(tmp_path)
    escribe_pdf(d / "gastos" / "uno.pdf", [["esto no es una factura"]])
    escribe_pdf(d / "ingresos" / "dos.pdf", [["tampoco"]])
    with pytest.raises(SystemExit) as e:
        procesar(d, d / "output", None)
    msg = str(e.value)
    assert "uno.pdf" in msg and "dos.pdf" in msg and "no se pudo leer" in msg
