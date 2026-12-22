"""Genera los asientos de una carpeta de datos.

Uso: python main.py CARPETA_DATOS [--salida CARPETA] [--cierre AAAA-MM-DD]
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
from validar_inputs import localizar, validar


def procesar(datos, salida, cierre=None):
    datos = localizar(datos)
    conteo = validar(datos)
    salida = Path(salida) if salida else datos / "output"
    salida.mkdir(parents=True, exist_ok=True)
    avisos = []
    plan = Plan(datos / "plan_cuentas.xlsx")
    facturas = [f for t in ("gasto", "ingreso") for f in leer_facturas.leer_carpeta(datos / f"{t}s", t, avisos)]
    movs = leer_extractos.leer_carpeta(datos / "extractos", plan, avisos)
    if not facturas and not movs:
        raise SystemExit("No se ha podido leer ningún documento.")
    if not cierre:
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
        except ValueError as e:
            avisos.append(Aviso("NO_PROCESADA", f.numero, f"{f.tercero}: {e}.", True))
    clas.cierra_dudas()

    apertura = conciliar.leer_apertura(datos / "sumas_saldos.xlsx")
    descuadre = sum((s for *_, s in apertura), CERO)
    if descuadre:
        avisos.append(Aviso("APERTURA_DESCUADRADA", "sumas_saldos.xlsx", f"Debe y haber difieren en {euros(abs(descuadre))}. Corregir antes de contabilizar.", True))
    for c, desc, s in apertura:
        if c.startswith("100") and s > 0:
            avisos.append(Aviso("CAPITAL_DEUDOR", c, f"{desc} tiene saldo deudor de {euros(s)}; el capital va siempre en el haber.", True))
    con = conciliar.Conciliador(plan, conciliar.leer_mapeo(datos / "mapeo_bancos.xlsx"), apertura, avisos, cambios)
    con.carga(buenas, asientos)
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
    bancos = conciliar.cuadre_bancos(movs, asientos, apertura)
    escribir_diario(salida / f"asientos_{periodo}.xlsx", asientos)
    escribir_trazabilidad(salida / f"trazabilidad_{periodo}.xlsx", asientos)
    escribir_log(salida / f"log_revision_{periodo}.md", periodo, avisos, asientos, bancos, conteo)
    for x in buenas + registrados:
        registro.anota(x.hash)
        if getattr(x, "huella", ""):
            registro.anota(x.huella)
    registro.guarda()
    print(f"{len(asientos)} asientos · {sum(a.critico for a in avisos)} avisos críticos · {salida}")
    return salida, periodo


if __name__ == "__main__":
    p = argparse.ArgumentParser(description="Genera asientos PGC Pymes desde facturas y extractos.")
    p.add_argument("datos")
    p.add_argument("--salida")
    p.add_argument("--cierre", type=fecha, help="fecha de cierre AAAA-MM-DD; por defecto, fin del último mes con documentos")
    x = p.parse_args()
    procesar(x.datos, x.salida, x.cierre)
