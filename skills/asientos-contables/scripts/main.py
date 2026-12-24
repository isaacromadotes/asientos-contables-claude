"""Genera los asientos de una carpeta de datos.

Uso: python main.py CARPETA_DATOS [--salida CARPETA] [--cierre AAAA-MM-DD] [--nif NIF_DE_TU_EMPRESA]
"""
import argparse
import calendar
from datetime import date
from pathlib import Path

import conciliar
import leer_extractos
import leer_facturas
from clasificar import Clasificador
from comun import CERO, Aviso, Plan, euros, fecha, norm
from duplicados import Registro, filtra_facturas
from divisas import Cambios
from generar_diario import comprobar, escribir_diario, escribir_trazabilidad
from generar_log import escribir_log
from pendientes import Pendientes
from validar_inputs import leer_empresa, localizar, validar

NO_LEIDOS = ("NO_PROCESADA", "NO_PROCESADO", "NO_LEIDO", "VARIAS_FACTURAS", "BANCO_AMBIGUO", "BANCO_SIN_CUENTA", "MANUAL_ERROR", "MANUAL_SIN_CONFIRMAR")


def recorta_al_cierre(facturas, movs, cierre, avisos):
    """Deja fuera lo posterior a la fecha de cierre y lo avisa. Lo que queda fuera no se registra: entrará al cerrar su mes."""
    tarde_f = [f for f in facturas if f.fecha > cierre]
    tarde_m = [m for m in movs if m.fecha > cierre]
    if tarde_f:
        avisos.append(Aviso("POSTERIOR_AL_CIERRE", f"{len(tarde_f)} facturas", f"Fechadas después del cierre ({cierre:%d/%m/%Y}); quedan fuera y no se registran: "
                            + "; ".join(f"{f.numero} {f.tercero} ({f.fecha:%d/%m/%Y})" for f in tarde_f) + ". Se contabilizarán al cerrar su mes."))
    if tarde_m:
        avisos.append(Aviso("POSTERIOR_AL_CIERRE", f"{len(tarde_m)} movimientos", f"Del banco, posteriores al cierre ({cierre:%d/%m/%Y}); quedan fuera y no se registran: "
                            + "; ".join(f"{m.doc} «{m.concepto}» ({m.fecha:%d/%m/%Y})" for m in tarde_m) + "."))
    return [f for f in facturas if f.fecha <= cierre], [m for m in movs if m.fecha <= cierre]


def avisa_solo_csv(datos, avisos):
    """cuentas_bancos y tipos_cambio solo se leen en CSV: si están en otro formato (guardados desde Excel), se dice."""
    for p in sorted(datos.iterdir()):
        if p.is_file() and p.stem.lower() in ("cuentas_bancos", "tipos_cambio") and p.suffix.lower() != ".csv":
            avisos.append(Aviso("NO_LEIDO", p.name, f"No se ha leído: guárdalo como CSV con el nombre {p.stem.lower()}.csv.", True))


def procesar(datos, salida, cierre=None, nif=None):
    datos = localizar(datos)
    conteo = validar(datos)
    salida = Path(salida) if salida else datos / "output"
    salida.mkdir(parents=True, exist_ok=True)
    mi_nif = nif or leer_empresa(datos).get("nif")
    avisos = []
    plan = Plan(datos / "plan_cuentas.xlsx")
    facturas = [f for t in ("gasto", "ingreso") for f in leer_facturas.leer_carpeta(datos / f"{t}s", t, avisos, mi_nif)]
    facturas += leer_facturas.leer_manual(datos, avisos)
    avisa_solo_csv(datos, avisos)
    movs = leer_extractos.leer_carpeta(datos / "extractos", plan, avisos, leer_extractos.leer_config(datos / "cuentas_bancos.csv", plan, avisos))
    if not facturas and not movs:
        motivos = [f"- {a.doc}: {a.texto}" for a in avisos if a.tipo in NO_LEIDOS]
        raise SystemExit("No se ha podido leer ningún documento." + ("\n" + "\n".join(motivos) if motivos else ""))
    if cierre:
        facturas, movs = recorta_al_cierre(facturas, movs, cierre, avisos)
    else:
        ult = max([f.fecha for f in facturas] + [m.fecha for m in movs])
        cierre = date(ult.year, ult.month, calendar.monthrange(ult.year, ult.month)[1])
    periodo = f"{cierre:%Y-%m}"

    registro = Registro(salida / "registro_hashes.json", periodo)
    facturas = filtra_facturas(facturas, registro, avisos)
    omitidos = [m for m in movs if registro.ya_contabilizado(m.hash)]
    if omitidos:
        avisos.append(Aviso("YA_CONTABILIZADO", f"{len(omitidos)} movimientos", "Contabilizados en otro período; se omiten."))
        movs = [m for m in movs if m not in omitidos]

    clas = Clasificador(plan, avisos, cierre)
    clas.revisa_nif(facturas)
    cambios = Cambios(datos / "tipos_cambio.csv")
    buenas, asientos = [], []
    for f in sorted(facturas, key=lambda f: f.fecha):
        try:
            cambios.a_euros(f)
            asientos.append(clas.factura(f))
            buenas.append(f)
        except ValueError as e:  # solo se aparta este documento; el resto del lote sigue
            avisos.append(Aviso("NO_PROCESADA", f.numero, f"{f.tercero}: {e}.", True))
    clas.cierra_dudas()

    apertura = conciliar.leer_apertura(datos / "sumas_saldos.xlsx")
    descuadre = sum((s for *_, s in apertura), CERO)
    if descuadre:
        avisos.append(Aviso("APERTURA_DESCUADRADA", "sumas_saldos.xlsx", f"Debe y haber difieren en {euros(abs(descuadre))}. Corregir antes de contabilizar.", True))
    for c, desc, s in apertura:
        if c.startswith("100") and s > 0:
            avisos.append(Aviso("CAPITAL_DEUDOR", c, f"{desc} tiene saldo deudor de {euros(s)}; el capital va siempre en el haber.", True))
    pendientes = Pendientes(salida / "pendientes.json", periodo)
    apertura_bancos = pendientes.apertura_bancos(apertura, avisos)
    con = conciliar.Conciliador(plan, conciliar.leer_mapeo(datos / "mapeo_bancos.xlsx"), apertura, avisos, cambios)
    con.carga(buenas, asientos, pendientes.cargar())
    contabilizados, registrados = [], []
    for m in sorted(movs, key=lambda m: m.fecha):
        a = con.movimiento(m, movs)
        if a and any(c is None for c, *_ in a.lineas):
            avisos.append(Aviso("FALTA_CUENTA", m.doc, f"«{m.concepto}» ({euros(m.importe)}): el plan no tiene la cuenta necesaria. No se ha contabilizado.", True))
        elif a:
            contabilizados.append(a)
            registrados.append(m)
        elif m.hash in con.reflejados:  # la otra mitad de un traspaso entre bancos propios
            registrados.append(m)
    con.pendientes(cierre)
    if any("nomina" in norm(m.concepto) for m in movs):
        avisos.append(Aviso("NOMINAS_NETAS", "nóminas", "Solo se registra el neto pagado; faltan bruto, IRPF y Seguridad Social de las nóminas."))
    minimo = min((m.saldo for m in movs if m.saldo is not None), default=CERO)
    if minimo < 0:
        avisos.append(Aviso("DESCUBIERTO", "bancos", f"El extracto llega a un saldo de {euros(minimo)} €. ¿Hay póliza de crédito?"))

    asientos = sorted(asientos + contabilizados, key=lambda a: a.fecha)
    comprobar(asientos, plan)
    bancos = conciliar.cuadre_bancos(movs, asientos, apertura_bancos)
    escribir_diario(salida / f"asientos_{periodo}.xlsx", asientos)
    escribir_trazabilidad(salida / f"trazabilidad_{periodo}.xlsx", asientos)
    escribir_log(salida / f"log_revision_{periodo}.md", periodo, avisos, asientos, bancos, conteo)
    for x in buenas + registrados:
        registro.anota(x.hash)
        if getattr(x, "huella", ""):
            registro.anota(x.huella)
    registro.guarda()
    pendientes.guarda([p for p in con.partidas if not p.apertura and p.pendiente > 0 and p.total > 0], apertura, apertura_bancos, asientos)
    print(f"{len(asientos)} asientos · {sum(a.critico for a in avisos)} avisos críticos · {salida}")
    return salida, periodo


if __name__ == "__main__":
    p = argparse.ArgumentParser(description="Genera asientos PGC Pymes desde facturas y extractos.")
    p.add_argument("datos")
    p.add_argument("--salida")
    p.add_argument("--cierre", type=fecha, help="fecha de cierre AAAA-MM-DD; por defecto, fin del último mes con documentos. Lo posterior queda fuera")
    p.add_argument("--nif", help="NIF de tu empresa (también puede ir en empresa.json)")
    x = p.parse_args()
    procesar(x.datos, x.salida, x.cierre, x.nif)
