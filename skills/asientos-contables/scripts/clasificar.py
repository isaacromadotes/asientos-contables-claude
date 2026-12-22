"""Convierte cada factura en su asiento, usando solo cuentas del plan del usuario."""
import json
import re
from collections import defaultdict
from datetime import timedelta
from decimal import Decimal
from pathlib import Path

from comun import CERO, Asiento, Aviso, euros, nif_valido, norm, redondea, solo_alnum, tokens

REGLAS = json.loads((Path(__file__).parent / "reglas_clasificacion.json").read_text("utf-8"))


class Clasificador:
    def __init__(self, plan, avisos, cierre):
        self.plan, self.avisos, self.cierre = plan, avisos, cierre
        self.dudas = []
        self.anticipos = {}

    def avisa(self, tipo, f, texto, critico=False):
        self.avisos.append(Aviso(tipo, f.numero, f"{f.tercero}: {texto}", critico))

    def cuenta(self, f, prefijos, *pistas):
        """Cuenta del plan; si no hay una clara, la anota como duda."""
        c, segura = self.plan.busca(prefijos, *pistas)
        if c is None:
            raise ValueError(f"el plan no tiene ninguna cuenta {prefijos}")
        if not segura:
            self.dudas.append((f, c))
        return c

    def tercero(self, f):
        pref = ("400", "410") if f.tipo == "gasto" else ("430",)
        return self.plan.parecida(pref, f.tercero) or self.cuenta(f, pref[0], "generales", "varios")

    def cuenta_iva(self, f, pct):
        return self.cuenta(f, "472" if f.tipo == "gasto" else "477", f"{pct}%")

    # --- comprobaciones sobre el conjunto ---
    def revisa_nif(self, facturas):
        por_nombre = defaultdict(list)
        for f in facturas:
            por_nombre[solo_alnum(f.tercero)].append(f)
        for grupo in por_nombre.values():
            for f in grupo[1:]:
                if f.nif != grupo[0].nif:
                    self.avisa("CIF_INVALIDO", f, f"el CIF {f.nif} no coincide con {grupo[0].nif} (fra. {grupo[0].numero}). ¿Corregir?", True)
        malos = sorted({(f.tercero, f.nif) for f in facturas if nif_valido(f.nif) is False or (nif_valido(f.nif) is None and f.zona == "ES")})
        if malos:
            self.avisos.append(Aviso("CIF_DIGITO_CONTROL", f"{len(malos)} terceros", "El dígito de control no es correcto. Verificar antes del modelo 347: "
                                     + "; ".join(f"{n} ({c})" for n, c in malos) + ".", True))

    # --- facturas ---
    def factura(self, f):
        divisa = f" ({euros(f.total_divisa)} {f.moneda} a {f.tasa})" if f.tasa else ""
        a = Asiento(f.fecha, f"Fra. {f.numero} {f.tercero}{divisa}", f.numero, f.hash, origen=f.fichero)
        n_dudas = len(self.dudas)
        if f.escaneada:
            self.avisa("ESCANEADO", f, f"documento escaneado; comprobar importes (base {euros(f.base)}, total {euros(f.total)}).")
        leido = f.total
        (self.gasto if f.tipo == "gasto" else self.ingreso)(f, a)
        if leido != f.total_doc and len(f.ivas) < 2:  # con varios tipos ya lo explica MULTIPLE_IVA
            self.avisa("TOTAL_NO_CUADRA", f, f"el total impreso es {euros(f.total_doc)}, pero base e impuestos suman {euros(leido)}. Puede faltar una línea por leer: revisar antes de contabilizar.", True)
        a.dudoso = len(self.dudas) > n_dudas or any(v.critico and v.doc == f.numero for v in self.avisos)
        return a

    def regla(self, f):
        for texto in (norm(f.concepto), norm(f.tercero)):
            for r in REGLAS["gastos"]:
                if re.search(r["si"], texto) and not (r.get("inmovilizado") and f.base < REGLAS["umbral_inmovilizado"]):
                    return r
        return None

    def cuenta_gasto(self, f):
        if f.zona == "EXTRA":
            return self.cuenta(f, "600", "importaci")
        r = self.regla(f)
        if r is None:
            c = self.cuenta(f, ("600", "602", "629"), "general", "varios", "otros")
            self.dudas.append((f, c))
            return c
        if r.get("inmovilizado"):
            c = self.plan.parecida((r["grupo"],), f.concepto, 0.3) or self.cuenta(f, r["grupo"], "maquinaria", "mobiliario", "informatic")
            self.avisa("INMOVILIZADO", f, f"alta en {c} por {euros(f.base)}. ¿% de amortización y fecha de puesta en marcha?", True)
            if "formacion" in f.texto:
                self.avisa("FORMACION_ACTIVADA", f, "el importe incluye formación, que es gasto y no mayor valor del activo. Pedir desglose.")
            return c
        c = self.cuenta(f, tuple(r["grupo"]) if isinstance(r["grupo"], list) else r["grupo"], *r.get("pista", []))
        if r.get("duda"):
            self.dudas.append((f, c))
        return c

    def gasto(self, f, a):
        ter = self.tercero(f)
        if f.rectificativa:
            dev = self.cuenta(f, "608", "devoluc")
            a.linea(ter, -f.total)
            a.linea(dev, f.base)
            for pct, _, c in f.ivas:
                a.linea(self.cuenta_iva(f, pct), c)
            return

        gasto, total = f.base, f.total
        ivas = f.ivas
        if re.search(r"\bticket\b|simplificad", f.texto) and "sin nif" in f.texto:
            gasto += sum((c for *_, c in ivas), CERO)
            ivas = []
            self.avisa("TICKET_SIN_NIF", f, f"sin NIF del receptor, el IVA no es deducible: se lleva todo a gasto ({euros(gasto)}). ¿Pedir factura completa?", True)
        if f.recargo:
            total -= f.recargo
            self.avisa("RE_ERRONEO", f, f"recargo de equivalencia de {euros(f.recargo)} que no corresponde a una sociedad. Se contabilizan "
                       f"{euros(total)} de {euros(f.total)}. ¿Reclamar factura rectificativa?", True)
            f.total = total
        if len(ivas) > 1:
            self.avisa("MULTIPLE_IVA", f, "varios tipos: " + "; ".join(f"{p}% de {euros(b)} = {euros(c)}" for p, b, c in ivas)
                       + f". Total con IVA {euros(total)} (impreso {euros(f.total_doc)}). ¿Confirmas el desglose?", True)

        m = re.search(r"recuperacion (?:del )?coste\s*([\d.,]+).*?carga financiera\s*([\d.,]+)", f.texto)
        if "leasing" in f.texto:
            # La cuota paga deuda a corto plazo; la 174 solo si el plan no tiene 524
            corto = "524" if self.plan.busca("524")[0] else "174"
            if m and (partes := [redondea(x.rstrip(".,").replace(".", "").replace(",", ".")) for x in m.groups()]) and sum(partes) == f.base:
                a.linea(self.cuenta(f, corto, "arrendamiento", "leasing"), partes[0])
                a.linea(self.cuenta(f, "662", "interes"), partes[1])
                self.avisa("LEASING", f, f"cuota desglosada en {euros(partes[0])} de principal y {euros(partes[1])} de intereses. ¿Correcto?", True)
            else:
                a.linea(self.cuenta(f, corto, "arrendamiento", "leasing"), gasto)
                self.avisa("LEASING", f, "la factura no desglosa principal e intereses; pedir cuadro de amortización.", True)
        else:
            capital = re.search(r"ampliacion (de )?capital", f.texto)
            cta = self.cuenta(f, "113", "voluntaria") if capital else self.cuenta_gasto(f)
            periodificado = self.periodifica(f, gasto) if cta.startswith("6") else CERO
            a.linea(cta, gasto - periodificado)
            a.linea(self.cuenta(f, "480", "anticipad") if periodificado else cta, periodificado)
            if f.suplidos:
                a.linea(cta, f.suplidos)
                self.avisa("SUPLIDOS", f, f"{euros(f.suplidos)} de suplidos, sin IVA ni retención. Se necesita el justificante a nombre de la empresa.")
            if capital:
                self.avisa("GASTO_AMPLIACION_CAPITAL", f, f"{euros(gasto + f.suplidos)} de gastos de ampliación de capital van contra reservas ({cta}), "
                           "no a resultados. Falta registrar su efecto fiscal en el Impuesto sobre Sociedades.")

        for pct, _, c in ivas:
            a.linea(self.cuenta_iva(f, pct), c)
        if f.zona == "UE":
            cuota = redondea(f.base * Decimal("0.21"))
            a.linea(self.cuenta(f, "472", "intracom"), cuota)
            a.linea(self.cuenta(f, "477", "intracom", "isp"), CERO, cuota)
            self.avisa("ISP_INTRACOM", f, f"se autorrepercute IVA del 21% ({euros(cuota)}), deducible a la vez. ¿Correcto? Incluir en el modelo 349.", True)
        elif f.zona == "EXTRA":
            self.avisa("IMPORTACION", f, "factura extracomunitaria sin IVA. ¿Tienes el DUA? Hace falta para el IVA de importación y los aranceles.", True)
        if f.retencion:
            alquiler = "alquiler" in f.texto or "arrendamiento" in f.texto
            pistas = [f"alquileres {f.ret_pct}%", "alquiler"] if alquiler else [f"profesionales {f.ret_pct}%", f"{f.ret_pct}%"]
            a.linea(self.cuenta(f, "4751", *pistas), CERO, f.retencion)
        a.linea(ter, CERO, total)

    def periodifica(self, f, gasto):
        """Parte del gasto anual que corresponde a meses posteriores al cierre."""
        if not re.search(r"\banual\b", norm(f.concepto)) or re.search(r"prorrat|cuota|mensual", norm(f.concepto)):
            return CERO
        try:
            fin = f.fecha.replace(year=f.fecha.year + 1)
        except ValueError:  # 29 de febrero
            fin = f.fecha.replace(year=f.fecha.year + 1, month=3, day=1)
        total, dias = (fin - f.fecha).days, max((self.cierre - f.fecha).days + 1, 0)
        if dias >= total:
            return CERO
        propio = redondea(gasto * dias / total)
        self.avisa("PERIODIFICACION", f, f"gasto anual repartido por días: {euros(propio)} al período ({dias} de {total} días) y "
                   f"{euros(gasto - propio)} anticipado. ¿La cobertura va del {f.fecha:%d/%m/%Y} al {fin - timedelta(days=1):%d/%m/%Y}?", True)
        return gasto - propio

    def ingreso(self, f, a):
        ter = self.tercero(f)
        a.linea(ter, f.total)
        ivas = [(self.cuenta_iva(f, pct), c) for pct, _, c in f.ivas]
        if f.rectificativa:
            a.linea(self.cuenta(f, "708", "devoluc"), CERO, f.base)
        elif re.match(r"anticipo", norm(f.concepto)):
            a.linea(self.cuenta(f, "438", "anticipo"), CERO, f.base)
            pct = re.search(r"(\d+)\s*%", f.concepto)
            self.anticipos[int(re.findall(r"\d+", f.numero)[-1])] = (f, int(pct.group(1)) if pct else None)
        else:
            venta = f.base
            m = re.search(r"compensa\w* (?:el )?anticipo\D*(\d+)", f.texto)
            if m:
                venta += self.compensa(f, a, int(m.group(1)))
            if f.zona == "UE":
                cta = self.cuenta(f, "700", "intracom")
                self.avisa("ENTREGA_INTRACOM", f, "exenta de IVA. Verificar el NIF-IVA en VIES e incluir en el modelo 349.")
            elif f.zona == "EXTRA":
                cta = self.cuenta(f, "700", "exportaci", "extracom")
                self.avisa("EXPORTACION", f, "exenta de IVA. Conservar el DUA de exportación.")
            else:
                r = next(r for r in REGLAS["ingresos"] if re.search(r["si"], norm(f.concepto)))
                cta = self.cuenta(f, r["grupo"], *r.get("pista", []))
            a.linea(cta, CERO, venta)
        for cta, c in ivas:
            a.linea(cta, CERO, c)

    def compensa(self, f, a, num):
        """Aplica un anticipo previo. Devuelve lo que hay que sumar a la venta."""
        previo = self.anticipos.get(num)
        if not previo or not tokens(previo[0].tercero) & tokens(f.tercero):
            self.avisa("ANTICIPO", f, f"compensa el anticipo {num}, que no está en el lote. Contabilizar a mano.", True)
            return CERO
        ant, pct = previo
        obra = redondea(ant.base * 100 / pct) if pct else None
        ok = obra == ant.base + f.base
        a.linea(self.cuenta(f, "438", "anticipo"), ant.base)
        self.avisa("ANTICIPO", f, f"se aplica el anticipo {ant.numero} ({euros(ant.base)}): venta total {euros(ant.base + f.base)}. "
                   + (f"Cuadra con un anticipo del {pct}%." if ok else "No se puede verificar que la base ya venga neta del anticipo: revisar."), not ok)
        return ant.base

    def cierra_dudas(self):
        if self.dudas:
            vistos = {(f.numero, c): f for f, c in self.dudas}
            self.avisos.append(Aviso("CUENTA_DUDOSA", f"{len(vistos)} facturas", "Confirmar la cuenta asignada: "
                                     + "; ".join(f"{n} {f.tercero} → {c} {self.plan.cuentas[c]}" for (n, c), f in vistos.items()) + "."))
