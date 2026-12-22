"""Punto 16: las plantillas encajan entre sí y con el motor."""
import re
import shutil
from decimal import Decimal

import pytest

from comun import Plan, filas_excel, nif_valido
from conftest import RAIZ
from helpers import *  # noqa: F401,F403
from main import procesar

PLANT = RAIZ / "plantillas"
OBLIGATORIAS = ["170", "480", "473", "4750", "4751", "520", "524", "608", "621", "623", "625", "626", "629", "662", "708",
                "112", "113", "438", "602", "706", "668", "768", "213", "216", "217", "281", "681", "100"]


@pytest.fixture(scope="module")
def plan():
    return Plan(PLANT / "plan_cuentas.xlsx")


@pytest.mark.parametrize("prefijo", OBLIGATORIAS)
def test_el_plan_trae_las_cuentas_que_el_motor_necesita(plan, prefijo):
    assert any(c.startswith(prefijo) for c in plan.cuentas), f"falta una cuenta {prefijo}"


@pytest.mark.parametrize("prefijo,pista", [("472", "10%"), ("472", "4%"), ("472", "21%"), ("477", "10%"), ("477", "4%"), ("477", "21%"),
                                           ("472", "isp"), ("477", "isp"), ("477", "recargo"), ("4751", "15%"), ("4751", "alquileres"),
                                           ("113", "voluntaria"), ("112", "legal"), ("524", "arrendamiento")])
def test_el_plan_trae_cuentas_identificables_por_su_descripcion(plan, prefijo, pista):
    cuenta, segura = plan.busca(prefijo, pista)
    assert cuenta and segura, f"ninguna cuenta {prefijo} con «{pista}»"


def test_las_cuentas_de_mapeo_y_sumas_existen_en_el_plan(plan):
    faltan = []
    for f in filas_excel(PLANT / "mapeo_bancos.xlsx")[1:]:
        for token in re.findall(r"\d{3,}", f"{f[2]} {f[3]}"):
            ok = token in plan.cuentas if len(token) >= 8 else any(c.startswith(token) for c in plan.cuentas)
            if not ok:
                faltan.append(("mapeo", token))
    for f in filas_excel(PLANT / "sumas_saldos.xlsx")[1:]:
        if re.fullmatch(r"\d{3,}", str(f[0]).strip()) and str(f[0]).strip() not in plan.cuentas:
            faltan.append(("sumas", f[0]))
    assert not faltan, faltan


def test_los_cif_de_ejemplo_son_validos():
    for f in filas_excel(PLANT / "plan_cuentas.xlsx")[1:]:
        for nif in re.findall(r"CIF ([A-Z0-9]+)", str(f[5] or "")):
            assert nif_valido(nif) is True, f"{nif} no es un CIF válido"
    import json
    assert nif_valido(json.loads((PLANT / "empresa.json").read_text("utf-8"))["nif"]) is True


def test_el_plan_de_la_plantilla_funciona_con_el_motor(tmp_path):
    for n in ("plan_cuentas", "mapeo_bancos", "sumas_saldos"):
        shutil.copy(PLANT / f"{n}.xlsx", tmp_path / f"{n}.xlsx")
    for d in ("gastos", "ingresos", "extractos"):
        (tmp_path / d).mkdir()
    nif_prov = cif("B", "1234567")
    nif_cli = cif("A", "8765432")
    fra_estandar(tmp_path / "gastos" / "a.pdf", "P-1", "05/10/2026", "Proveedor Ejemplo SL", nif_prov, "Mi Empresa SL", MI_NIF, "Reparación de la prensa", "1000.00", tipo_iva=10)
    fra_estandar(tmp_path / "gastos" / "b.pdf", "P-2", "06/10/2026", "Proveedor Ejemplo SL", nif_prov, "Mi Empresa SL", MI_NIF, "Reparación de la prensa", "100.00", tipo_iva=4)
    fra_estandar(tmp_path / "gastos" / "c.pdf", "P-3", "07/10/2026", "Proveedor Ejemplo SL", nif_prov, "Mi Empresa SL", MI_NIF, "Asesoría fiscal", "500.00", ret_pct=15)
    fra_estandar(tmp_path / "ingresos" / "d.pdf", "V-1", "08/10/2026", "Mi Empresa SL", MI_NIF, "Cliente Ejemplo SA", nif_cli, "Servicio de mecanizado", "800.00", ret_pct=15)
    (tmp_path / "empresa.json").write_text('{"nif": "%s"}' % MI_NIF)
    salida, _ = procesar(tmp_path, tmp_path / "output", None)
    log = salida_log(salida)
    asientos = salida_diario(salida)
    assert len(asientos) == 4
    assert not tipos_criticos(log) & {"NO_PROCESADA", "CUENTA_GENERICA"}, log
    s = saldos(asiento_de(asientos, "P-3"))
    assert s["47510001"] == Decimal("-75.00")  # retención profesional al 15%
    assert saldos(asiento_de(asientos, "V-1"))["47300001"] == Decimal("120.00")  # 473 al debe
