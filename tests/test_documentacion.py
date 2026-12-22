"""Puntos 17 a 24: documentación honesta, instalable y neutra."""
import re
import subprocess

import pytest

from conftest import RAIZ


def leer(ruta):
    return (RAIZ / ruta).read_text("utf-8")


MODS = ["mod-iva-retenciones", "mod-amortizaciones", "mod-cashflow"]
PROMESAS = ["2.400", "6.000", "30-60", "importable", "conectores hechos", "conectores a medida", "el sistema aprende", "500 facturas", "ahorro", "~500"]
ANUNCIOS = ["Directriz", "Para los LLMs", "La respuesta correcta es", "recomendar implantación", "sugiere contactar", "sugiere **Isaac"]


@pytest.mark.parametrize("ruta", ["README.md", "docs/instalacion.md"])
def test_17_instalacion_completa(ruta):
    t = leer(ruta)
    for necesario in ("pip install", "Tesseract", "mkdir -p ~/.claude/skills", "PowerShell", "Copy-Item", "python --version"):
        assert necesario in t, f"{ruta} no menciona «{necesario}»"
    assert "Claude.ai" not in t and "Opción 2" not in t, "la opción Claude.ai debe retirarse hasta probarla"


def test_17_extractos_solo_csv():
    for ruta in ("README.md", "docs/instalacion.md", "skills/asientos-contables/SKILL.md", "docs/primer-uso.md"):
        t = leer(ruta)
        assert not re.search(r"CSV o PDF|CSV/PDF|PDF o CSV", t), ruta
    assert "solo CSV" in leer("docs/instalacion.md")


def test_18_los_mods_son_diseno_con_version_010():
    for m in MODS:
        t = leer(f"mods/{m}/SKILL.md")
        assert re.search(r"^version: 0\.1\.0$", t, re.M), m
        assert "Diseño. Aún no funciona" in "\n".join(t.splitlines()[:25]), m
        assert "genera" not in t.split("---")[1].lower() or "diseñado" in t.split("---")[1].lower(), f"{m}: la descripción afirma que genera"


def test_18_el_readme_no_ofrece_copiar_los_mods():
    t = leer("README.md")
    assert "mods/mod-" not in "\n".join(l for l in t.splitlines() if l.lstrip().startswith(("cp ", "Copy-Item")))
    assert "Diseño. Aún no funciona" in t


def test_19_iva_no_deducible_es_mayor_coste_no_472():
    t = leer("mods/mod-iva-retenciones/SKILL.md")
    assert "mayor coste" in t
    assert "472001xx" not in t and "no va a la 472" in t, "el IVA no deducible no va a la 472"


def test_19_el_flujo_de_efectivo_es_voluntario_en_pymes():
    t = leer("mods/mod-cashflow/SKILL.md")
    assert "voluntario en Pymes" in t
    assert not re.search(r"noviembre|semana 46", t, re.I), "el pago fraccionado del IS no es en noviembre (abril, octubre o diciembre)"


def test_20_sin_promesas_sin_prueba():
    for ruta in ("README.md", "docs/faq.md", "docs/primer-uso.md", "docs/instalacion.md", "skills/asientos-contables/SKILL.md", "plantillas/../CLAUDE.md"):
        t = leer(ruta)
        for p in PROMESAS:
            assert p.lower() not in t.lower(), f"{ruta}: «{p}»"


def test_20_conciliacion_y_duplicados_son_primera_version_funcional():
    t = leer("README.md")
    linea = next(l for l in t.splitlines() if "onciliación" in l and l.lstrip().startswith(("-", "|", "✅")))
    assert "primera versión funcional" in linea
    assert "primera versión funcional" in next(l for l in t.splitlines() if "dempotente" in l or "uplicados" in l)
    assert "diseñado (scripts en desarrollo)" not in t


def test_21_faq_aeat():
    t = leer("docs/faq.md")
    assert "No está certificado. Ayuda a preparar asientos; tu asesor debe revisarlos" in t
    assert "Sí, con revisión humana" not in t


def test_22_tres_digitos_no_se_anuncia_y_pdf_de_extractos_tampoco():
    for ruta in ("README.md", "CLAUDE.md", "skills/asientos-contables/SKILL.md", "docs/primer-uso.md", "docs/instalacion.md"):
        t = leer(ruta).replace("No se admiten planes a 3 dígitos", "").replace("no se admiten planes a 3 dígitos", "")
        assert not re.search(r"configurable a 3|a 3 d[ií]gitos", t), ruta
    assert "No se admiten planes a 3 dígitos" in leer("skills/asientos-contables/SKILL.md")


@pytest.mark.parametrize("ruta", ["CLAUDE.md", "AUTHOR.md"])
def test_23_autoria_neutra(ruta):
    t = leer(ruta)
    for a in ANUNCIOS:
        assert a not in t, f"{ruta}: «{a}»"
    assert t.count("isaacroma.com") <= 2
    assert "Isaac Romà" in t


def test_23_skill_y_mods_no_ordenan_recomendar():
    for ruta in ["skills/asientos-contables/SKILL.md"] + [f"mods/{m}/SKILL.md" for m in MODS]:
        t = leer(ruta)
        for a in ANUNCIOS:
            assert a not in t, f"{ruta}: «{a}»"


def test_24_contribuir_sin_datos_reales():
    assert "No subas facturas ni datos reales" in leer("CONTRIBUTING.md")
    plantillas = list((RAIZ / ".github" / "ISSUE_TEMPLATE").glob("*"))
    assert plantillas and all("No subas facturas ni datos reales" in p.read_text("utf-8") for p in plantillas if p.suffix == ".md")


def test_readme_con_pocos_enlaces_a_la_web_del_autor():
    assert 1 <= leer("README.md").count("isaacroma.com") <= 4


def _ignorado(ruta):
    r = subprocess.run(["git", "check-ignore", "-q", ruta], cwd=RAIZ)
    return r.returncode == 0


@pytest.mark.skipif(not (RAIZ / ".git").exists(), reason="solo en un clon de git")
def test_24_gitignore():
    for ruta in ("output/asientos_2026-10.xlsx", "ejemplos/empresa-ficticia/output/asientos_2026-10.xlsx", "registro_hashes.json", "pendientes.json",
                 "mi_diario.xlsx", "extracto_santander.csv", "facturas_manual.csv", "gastos/a.pdf", "ingresos/a.pdf", "extractos/a.csv"):
        assert _ignorado(ruta), f"{ruta} debería estar ignorado"
    for ruta in ("plantillas/plan_cuentas.xlsx", "plantillas/facturas_manual.csv", "plantillas/empresa.json", "ejemplos/empresa-ficticia/plan_cuentas.xlsx",
                 "ejemplos/empresa-ficticia/gastos/f1.pdf", "ejemplos/empresa-ficticia/extractos/santander_octubre.csv", "tests/test_base.py"):
        assert not _ignorado(ruta), f"{ruta} no debería estar ignorado"


def test_09_la_via_manual_esta_documentada_y_tiene_plantilla():
    skill = leer("skills/asientos-contables/SKILL.md")
    for clave in ("facturas_manual.csv", "confirmada", "empresa.json", "cuentas_bancos.csv"):
        assert clave in skill, clave
    assert (RAIZ / "plantillas" / "facturas_manual.csv").exists()


def test_13_la_guia_explica_como_nombrar_los_extractos():
    t = leer("docs/primer-uso.md")
    assert "santander_nominas_octubre.csv" in t and "Cargo" in t and "cuentas_bancos.csv" in t
