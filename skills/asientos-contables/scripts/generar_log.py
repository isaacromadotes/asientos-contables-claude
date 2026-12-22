"""Escribe el log de revisión en Markdown."""
from comun import euros


def escribir_log(ruta, periodo, avisos, asientos, bancos, conteo):
    crit = [a for a in avisos if a.critico]
    info = [a for a in avisos if not a.critico]
    debe = sum(d for a in asientos for _, d, _ in a.lineas)
    haber = sum(h for a in asientos for _, _, h in a.lineas)
    l = [f"# Log de revisión {periodo}", "",
         f"- Documentos: {conteo['gastos']} gastos, {conteo['ingresos']} ingresos, {conteo['extractos']} extractos",
         f"- Asientos: {len(asientos)} · Debe {euros(debe)} · Haber {euros(haber)}",
         f"- Avisos: {len(crit)} críticos, {len(info)} informativos", "", "## Bancos", ""]
    for banco, extracto, libro in bancos:
        if extracto is None:
            l.append(f"- {banco}: sin saldo en el extracto · contable {euros(libro)} · no se puede comprobar contra el banco")
            continue
        dif = libro - extracto
        l.append(f"- {banco}: extracto {euros(extracto)} · contable {euros(libro)} · " + ("cuadra" if not dif else f"DIFERENCIA {euros(dif)}"))
    for titulo, grupo in (("Avisos críticos", crit), ("Informativos", info)):
        l += ["", f"## {titulo}", ""] + [f"{i}. **{a.tipo}** · {a.doc} · {a.texto}" for i, a in enumerate(grupo, 1)]
    ruta.write_text("\n".join(l) + "\n", "utf-8")
