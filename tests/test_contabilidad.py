"""Bloque 1 de la auditoría: errores contables (puntos 1 a 6)."""
from decimal import Decimal

from helpers import *  # noqa: F401,F403
from main import procesar

D = Decimal


def ejecuta(d, cierre=None):
    salida, _ = procesar(d, d / "output", cierre)
    return salida_diario(salida), salida_log(salida)


def gasto(d, nombre="g.pdf", **kw):
    base = dict(numero="2026-001", fecha="05/10/2026", emisor="Suministros Levante SL", nif_e=NIF_LEVANTE,
                receptor="Tornillería Norte SL", nif_r=MI_NIF, concepto="Reparación de la prensa", base="1000.00")
    base.update(kw)
    a = base
    return fra_estandar(d / "gastos" / nombre, a.pop("numero"), a.pop("fecha"), a.pop("emisor"), a.pop("nif_e"),
                        a.pop("receptor"), a.pop("nif_r"), a.pop("concepto"), a.pop("base"), **a)


def venta(d, nombre="v.pdf", **kw):
    base = dict(numero="V-2026-001", fecha="06/10/2026", emisor="Tornillería Norte SL", nif_e=MI_NIF,
                receptor="Comercial Iberica SA", nif_r=NIF_CLIENTE, concepto="Servicio de mecanizado", base="1000.00")
    base.update(kw)
    a = base
    return fra_estandar(d / "ingresos" / nombre, a.pop("numero"), a.pop("fecha"), a.pop("emisor"), a.pop("nif_e"),
                        a.pop("receptor"), a.pop("nif_r"), a.pop("concepto"), a.pop("base"), **a)


# --- 1. retención, recargo y abono con retención -------------------------------------------------

def test_01_venta_con_retencion_lleva_473_al_debe(tmp_path):
    d = crea_datos(tmp_path)
    venta(d, ret_pct=15)
    a, log = ejecuta(d)
    assert saldos(a[0]) == {"43000001": D("1060.00"), "47300001": D("150.00"), "70500001": D("-1000.00"), "47700021": D("-210.00")}


def test_01_venta_con_recargo_va_al_haber_de_una_477(tmp_path):
    d = crea_datos(tmp_path)
    venta(d, concepto="Venta de piezas", recargo="52.00")
    a, log = ejecuta(d)
    s = saldos(a[0])
    assert s["47700052"] == D("-52.00") and s["43000001"] == D("1262.00") and sum(s.values()) == 0


def test_01_abono_de_venta_con_retencion_cuadra(tmp_path):
    d = crea_datos(tmp_path)
    venta(d, rectificativa=True, signo=-1, ret_pct=15)
    a, log = ejecuta(d)
    assert saldos(a[0]) == {"43000001": D("-1060.00"), "47300001": D("-150.00"), "70800001": D("1000.00"), "47700021": D("210.00")}
    assert "NO_PROCESADA" not in tipos_criticos(log)


def test_01_abono_de_compra_con_retencion_cuadra(tmp_path):
    d = crea_datos(tmp_path)
    gasto(d, rectificativa=True, signo=-1, ret_pct=15, concepto="Honorarios de asesoría")
    a, log = ejecuta(d)
    assert saldos(a[0]) == {"40000001": D("1060.00"), "47510001": D("150.00"), "60800001": D("-1000.00"), "47200021": D("-210.00")}


# --- 2. un documento que no cuadra no para el lote -----------------------------------------------

def test_02_documento_descuadrado_se_aparta_y_el_lote_sigue(tmp_path, monkeypatch):
    import clasificar
    d = crea_datos(tmp_path)
    gasto(d, "bueno.pdf")
    gasto(d, "malo.pdf", numero="MALA-77")
    original = clasificar.Clasificador.gasto

    def roto(self, f, a):
        original(self, f, a)
        if f.numero == "MALA-77":
            a.linea("62200001", D("5.00"))  # descuadre provocado

    monkeypatch.setattr(clasificar.Clasificador, "gasto", roto)
    a, log = ejecuta(d)
    assert [x["doc"] for x in a] == ["2026-001"]
    crit = [l for t, c, l in avisos(log) if c and "MALA-77" in l]
    assert crit and "no cuadra" in crit[0]


# --- 3. rectificativa con importes en positivo ---------------------------------------------------

def test_03_rectificativa_en_positivo_se_contabiliza_como_abono(tmp_path):
    d = crea_datos(tmp_path)
    gasto(d, rectificativa=True, signo=1)
    a, log = ejecuta(d)
    assert saldos(a[0]) == {"40000001": D("1210.00"), "60800001": D("-1000.00"), "47200021": D("-210.00")}
    assert "ABONO_IMPORTES_POSITIVOS" in tipos_criticos(log)


def test_03_venta_rectificativa_en_positivo_tambien(tmp_path):
    d = crea_datos(tmp_path)
    venta(d, rectificativa=True, signo=1)
    a, log = ejecuta(d)
    assert saldos(a[0])["70800001"] == D("1000.00") and saldos(a[0])["43000001"] == D("-1210.00")
    assert "ABONO_IMPORTES_POSITIVOS" in tipos_criticos(log)


# --- 4. inversión del sujeto pasivo nacional -----------------------------------------------------

def test_04_isp_nacional_autorrepercute_iva(tmp_path):
    d = crea_datos(tmp_path)
    gasto(d, tipo_iva=None, concepto="Mantenimiento de fachada. Inversión del sujeto pasivo (art. 84 LIVA)")
    a, log = ejecuta(d)
    assert saldos(a[0]) == {"62200001": D("1000.00"), "47200090": D("210.00"), "47700090": D("-210.00"), "40000001": D("-1000.00")}
    assert "ISP_NACIONAL" in tipos_criticos(log)


# --- 5. proveedor de fuera de la UE --------------------------------------------------------------

def test_05_servicio_extracomunitario_autorrepercute_y_no_pide_dua(tmp_path):
    d = crea_datos(tmp_path)
    gasto(d, emisor="Cloudsoft Inc", nif_e="US123456789", tipo_iva=None, concepto="Suscripción de software en la nube (cloud)")
    a, log = ejecuta(d)
    assert saldos(a[0]) == {"62900001": D("1000.00"), "47200090": D("210.00"), "47700090": D("-210.00"), "40000004": D("-1000.00")}
    assert "DUA" not in log and "IMPORTACION" not in {t for t, *_ in avisos(log)}
    assert "ISP_EXTRACOM" in tipos_criticos(log)


def test_05_bien_extracomunitario_mantiene_el_aviso_del_dua(tmp_path):
    d = crea_datos(tmp_path)
    gasto(d, emisor="Steelworks Ltd", nif_e="US987654321", tipo_iva=None, concepto="Acero inoxidable en chapa")
    a, log = ejecuta(d)
    assert saldos(a[0]) == {"60000002": D("1000.00"), "40000005": D("-1000.00")}
    assert "IMPORTACION" in tipos_criticos(log)


def test_05_extracomunitario_poco_claro_pregunta(tmp_path):
    d = crea_datos(tmp_path)
    gasto(d, emisor="Steelworks Ltd", nif_e="US987654321", tipo_iva=None, concepto="Pedido 77")
    a, log = ejecuta(d)
    assert "IMPORTACION" in tipos_criticos(log)  # se contabiliza como bien, pero se pregunta, todo en un solo aviso
    assert "¿es un servicio o un bien?" in log.lower()


# --- 6. terceros e IVA sin cuenta ----------------------------------------------------------------

def test_06_proveedor_nuevo_usa_la_generica_con_aviso_critico(tmp_path):
    d = crea_datos(tmp_path)
    gasto(d, emisor="Nueva Empresa Gamma SL", nif_e=cif("B", "4700003"))
    a, log = ejecuta(d)
    s = saldos(a[0])
    assert "40000002" in s and "40000001" not in s
    assert "CUENTA_GENERICA" in tipos_criticos(log)


def test_06_proveedor_nuevo_sin_generica_pide_el_alta(tmp_path):
    plan = [p for p in PLAN if p[0] not in ("40000002", "40000004", "40000005", "41000001")]
    d = crea_datos(tmp_path, plan=plan)
    gasto(d, emisor="Nueva Empresa Gamma SL", nif_e=cif("B", "4700003"))
    gasto(d, "ok.pdf", numero="2026-002")
    a, log = ejecuta(d)
    assert [x["doc"] for x in a] == ["2026-002"]
    linea = next(l for t, c, l in avisos(log) if c and t == "NO_PROCESADA")
    assert "Nueva Empresa Gamma" in linea and "alta" in linea


def test_06_cliente_nuevo_usa_la_generica(tmp_path):
    d = crea_datos(tmp_path)
    venta(d, receptor="Cliente Nuevo Omega SL", nif_r=cif("B", "4800006"))
    a, log = ejecuta(d)
    assert "43000002" in saldos(a[0]) and "43000001" not in saldos(a[0])
    assert "CUENTA_GENERICA" in tipos_criticos(log)


def test_06_falta_la_cuenta_de_ese_tipo_de_iva(tmp_path):
    plan = [p for p in PLAN if p[0] != "47200010"]
    d = crea_datos(tmp_path, plan=plan)
    gasto(d, tipo_iva=10)
    a, log = ejecuta(d)
    assert a == []
    linea = next(l for t, c, l in avisos(log) if c and t == "NO_PROCESADA")
    assert "10%" in linea and "alta" in linea


def test_06_falta_iva_pero_hay_cuenta_generica_de_iva(tmp_path):
    plan = [p for p in PLAN if p[0] != "47200010"] + [("47200000", "HP IVA soportado")]
    d = crea_datos(tmp_path, plan=plan)
    gasto(d, tipo_iva=10)
    a, log = ejecuta(d)
    assert "47200000" in saldos(a[0])
    assert "CUENTA_GENERICA" in tipos_criticos(log)
