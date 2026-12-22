"""Puntos menores de la auditoría."""
import openpyxl
import pytest

from helpers import *  # noqa: F401,F403
from main import procesar


def ejecuta(d, cierre=None):
    salida, _ = procesar(d, d / "output", cierre)
    return salida, salida_diario(salida), salida_log(salida)


def test_pago_duplicado_es_aviso_critico(tmp_path):
    d = crea_datos(tmp_path)
    fra_estandar(d / "gastos" / "a.pdf", "2026-001", "05/10/2026", "Suministros Levante SL", NIF_LEVANTE,
                 "Tornillería Norte SL", MI_NIF, "Reparación de la prensa", "1000.00")
    extracto(d / "extractos" / "santander_oct.csv",
             [("10/10/2026", "TRANSFERENCIA Suministros Levante fra 2026-001", "-1.210,00", "3790,00"),
              ("11/10/2026", "TRANSFERENCIA Suministros Levante fra 2026-001", "-1.210,00", "2580,00")])
    _, a, log = ejecuta(d)
    assert "EXCESO" in tipos_criticos(log)


def test_regla_de_mapeo_mal_escrita_da_un_mensaje_claro(tmp_path):
    d = crea_datos(tmp_path, mapeo=MAPEO + [("(COMISION", "Pago", "62600001", "57200001", 5)])
    extracto(d / "extractos" / "santander_oct.csv", [("10/10/2026", "COMISION", "-5,00", "4995,00")])
    with pytest.raises(SystemExit) as e:
        procesar(d, d / "output", None)
    assert "expresión regular" in str(e.value) and "(COMISION" in str(e.value) and "fila 5" in str(e.value)


def test_concepto_que_empieza_por_igual_se_guarda_como_texto(tmp_path):
    d = crea_datos(tmp_path)
    extracto(d / "extractos" / "santander_oct.csv", [("10/10/2026", "=1+1 COMISION", "-5,00", "4995,00")])
    salida, a, log = ejecuta(d)
    hoja = openpyxl.load_workbook(sorted(salida.glob("asientos_*.xlsx"))[0]).active
    celdas = [c for fila in hoja.iter_rows(min_row=2) for c in fila if isinstance(c.value, str) and c.value.startswith("=")]
    assert celdas and all(c.data_type == "s" for c in celdas)


def test_importe_ilegible_en_sumas_y_saldos_da_un_mensaje_claro(tmp_path):
    d = crea_datos(tmp_path, apertura=[("57200001", "Banco Santander c/c", "1,234", 0), ("10000000", "Capital", 0, 1234)])
    fra_estandar(d / "gastos" / "a.pdf", "2026-001", "05/10/2026", "Suministros Levante SL", NIF_LEVANTE,
                 "Tornillería Norte SL", MI_NIF, "Reparación de la prensa", "1000.00")
    with pytest.raises(SystemExit) as e:
        procesar(d, d / "output", None)
    assert "sumas_saldos.xlsx" in str(e.value) and "57200001" in str(e.value) and "ambiguo" in str(e.value)
