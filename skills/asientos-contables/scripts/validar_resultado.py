"""Compara la salida con los casos de resultado_esperado.xlsx. Solo lee los ficheros generados.

Uso: python validar_resultado.py CARPETA_DATOS CARPETA_SALIDA [--minimo 20]
Las comprobaciones concretas de cada caso están en referencia/comprobaciones.json del dataset.
"""
import argparse
import json
import re
import sys
from collections import defaultdict
from decimal import Decimal
from pathlib import Path

from comun import CERO, filas_excel, importe
from validar_inputs import localizar


def leer_salida(salida):
    diario = sorted(Path(salida).glob("asientos_*.xlsx"))[-1]
    asientos = defaultdict(lambda: {"concepto": "", "lineas": []})
    for f in filas_excel(diario)[1:]:
        asientos[f[1]]["concepto"] = f[5]
        asientos[f[1]]["lineas"].append((str(f[2]), importe(f[3]), importe(f[4])))
    log = diario.with_name(diario.name.replace("asientos_", "log_revision_")).with_suffix(".md").read_text("utf-8")
    criticos = log.split("## Avisos críticos")[1].split("## Informativos")[0]
    avisos = [(t, l, l in criticos) for l in log.splitlines() if (m := re.match(r"\d+\. \*\*(\w+)\*\*", l)) for t in [m.group(1)]]
    return list(asientos.values()), avisos, log


def comprueba(c, asientos, avisos):
    """Devuelve None si pasa o el motivo del fallo."""
    if "n_asientos" in c:
        n = sum(bool(re.search(c["n_asientos"], a["concepto"])) for a in asientos)
        return None if n == c["n"] else f"{n} asientos de {c['n_asientos']}, se esperaba {c['n']}"
    if "neto_cero" in c:
        neto = defaultdict(lambda: CERO)
        for a in asientos:
            if re.search(c["neto_cero"], a["concepto"]):
                for cta, d, h in a["lineas"]:
                    neto[cta] += d - h
        return None if neto and not any(neto.values()) else f"neto {dict(neto)}"
    if "asiento" in c:
        cand = [a for a in asientos if re.search(c["asiento"], a["concepto"])]
        if len(cand) != 1:
            return f"{len(cand)} asientos para {c['asiento']}"
        libres = list(cand[0]["lineas"])
        for pref, d, h in c["lineas"]:
            l = next((x for x in libres if x[0].startswith(pref) and x[1:] == (Decimal(d), Decimal(h))), None)
            if not l:
                return f"falta {pref} D{d} H{h} en {[(x[0], str(x[1]), str(x[2])) for x in cand[0]['lineas']]}"
            libres.remove(l)
        malas = [x[0] for x in cand[0]["lineas"] if x[0].startswith(tuple(c.get("sin", ["-"])))]
        return f"no debería usar {malas}" if malas else None
    ok = any(t == c["aviso"] and all(x in l for x in c["contiene"]) and (cr or not c.get("critico")) for t, l, cr in avisos)
    return None if ok else f"falta el aviso {c['aviso']} con {c['contiene']}"


def main():
    p = argparse.ArgumentParser()
    p.add_argument("datos")
    p.add_argument("salida")
    p.add_argument("--minimo", type=int, default=20)
    x = p.parse_args()
    ref = localizar(x.datos) / "referencia"
    nombres = {m.group(1): m.group(2) for f in filas_excel(ref / "resultado_esperado.xlsx") if (m := re.match(r"\s*(\d+)\. (.+)", str(f[0])))}
    esp = json.loads((ref / "comprobaciones.json").read_text("utf-8"))
    asientos, avisos, log = leer_salida(x.salida)
    pasan = 0
    for n, nombre in nombres.items():
        fallos = [r for c in esp["casos"].get(n, []) if (r := comprueba(c, asientos, avisos))]
        if n not in esp["casos"]:
            fallos = ["sin comprobaciones definidas"]
        pasan += not fallos
        print(f"{'OK   ' if not fallos else 'FALLO'} {n:>2}. {nombre}" + "".join(f"\n         - {r}" for r in fallos))
    g, ok = esp["globales"], pasan >= x.minimo
    n_crit = sum(c for *_, c in avisos)
    descuadres = [a["concepto"] for a in asientos if sum(d - h for _, d, h in a["lineas"])]
    print(f"\nCASOS: {pasan}/{len(nombres)} (mínimo {x.minimo})")
    print(f"Partida doble: {'OK' if not descuadres else descuadres}")
    print(f"Avisos críticos: {n_crit} (esperado {g['criticos_min']}-{g['criticos_max']})")
    for banco, saldo in g["saldos_extracto"].items():
        m = re.search(rf"- {banco}: extracto (\S+) · contable (\S+)", log)
        ext, lib = (importe(m.group(1)), importe(m.group(2))) if m else (None, None)
        print(f"{banco}: esperado {saldo} · extracto {ext} {'OK' if ext == Decimal(saldo) else 'FALLO'} · contable {lib} {'OK' if lib == Decimal(saldo) else 'NO CUADRA'}")
    sys.exit(0 if ok and not descuadres else 1)


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    main()
