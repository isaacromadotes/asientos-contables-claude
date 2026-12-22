"""Convierte cada factura en su asiento, usando solo cuentas del plan del usuario.

Regla de oro: ante la duda, aviso crítico. Un documento que no se puede contabilizar con seguridad se aparta
(ValueError) y el resto del lote sigue; nunca se escribe un asiento erróneo en silencio.
"""
import json
import re
from collections import defaultdict
from datetime import timedelta
from decimal import Decimal
from pathlib import Path

from comun import CERO, Asiento, Aviso, euros, nif_valido, norm, redondea, solo_alnum, tokens

REGLAS = json.loads((Path(__file__).parent / "reglas_clasificacion.json").read_text("utf-8"))
GENERICAS = ("generales", "varios", "diversos", "otros")  # cuentas de tercero «de reserva»
ISP_TEXTO = re.compile(r"inversion (?:del |de )?sujeto pasivo|\bisp\b")
PISTAS_ISP = ("isp", "inversion", "sujeto pasivo", "intracom")
NO_GENERICA_IVA = re.compile(r"isp|intracom|inversion|recargo|importaci|exento|no deducible|devoluc|%")
TIPO_ISP_POR_DEFECTO = 21


class Clasificador:
    def __init__(self, plan, avisos, cierre):
        self.plan, self.avisos, self.cierre = plan, avisos, cierre
        self.dudas, self.genericas = [], []
        self.anticipos = {}

    def avisa(self, tipo, f, texto, critico=False):
        self.avisos.append(Aviso(tipo, f.numero, f"{f.tercero}: {texto}", critico))

    # --- cuentas ---
    def cuenta(self, f, prefijos, *pistas):
        """Cuenta del plan; si no hay una clara, la anota como duda."""
        c, segura = self.plan.busca(prefijos, *pistas)
        if c is None:
            raise ValueError(f"el plan no tiene ninguna cuenta {prefijos}")
        if not segura:
            self.dudas.append((f, c))
        return c

    def cuenta_estricta(self, f, prefijo, que, *pistas):
        """Cuenta que no admite suposiciones: la única del prefijo, o la que coincide con una pista. Si no, hay que darla de alta."""
        candidatas = [c for c in self.plan.cuentas if c.startswith(prefijo)]
        if len(candidatas) == 1:
            return candidatas[0]
        c, segura = self.plan.busca(prefijo, *pistas)
        if c and segura:
            return c
        raise ValueError(f"el plan no tiene una cuenta {prefijo} para {que}: pedir el alta de la subcuenta antes de contabilizar")

    def tercero(self, f):
        """Subcuenta del proveedor o cliente. Sin cuenta propia: la genérica, con aviso crítico; sin genérica, no se contabiliza."""
        pref = ("400", "410") if f.tipo == "gasto" else ("430",)
        quien = "proveedor" if f.tipo == "gasto" else "cliente"
        propia = self.plan.parecida(pref, f.tercero)
        if propia:
            return propia
        c, segura = self.plan.busca(pref, *GENERICAS)
        if c and segura:
            self.genericas.append((f, f"{quien} sin cuenta propia: {f.tercero}", f"{c} {self.plan.cuentas[c]}"))
            return c
        raise ValueError(f"el plan no tiene cuenta propia para este {quien} ni una genérica: pedir el alta de una subcuenta {pref[0]}")

    def cuenta_iva(self, f, pct):
        """Cuenta de IVA del tipo exacto. Si no existe, una genérica con aviso crítico; si tampoco, no se contabiliza."""
        pref = "472" if f.tipo == "gasto" else "477"
        c, segura = self.plan.busca(pref, f"{pct}%")
        if c and segura:
            return c
        genericas = [g for g, d in self.plan.cuentas.items() if g.startswith(pref) and not NO_GENERICA_IVA.search(norm(d))]
        if genericas:
            self.genericas.append((f, f"falta la cuenta de IVA del {pct}%", f"{genericas[0]} {self.plan.cuentas[genericas[0]]}"))
            return genericas[0]
        raise ValueError(f"el plan no tiene cuenta {pref} para el IVA del {pct}%: pedir el alta antes de contabilizar")

    # --- comprobaciones sobre el conjunto ---
    def revisa_nif(self, facturas):
        por_nombre = defaultdict(list)
        for f in facturas:
            por_nombre[solo_alnum(f.tercero)].append(f)
        for grupo in por_nombre.values():
            for f in grupo[1:]:
                if f.nif != grupo[0].nif:
                    self.avisa("CIF_INVALIDO", f, f"el CIF {f.nif} no coincide con {grupo[0].nif} (fra. {grupo[0].numero}). ¿Corregir?", True)
        sin_nif = [f for f in facturas if not f.nif]
        if sin_nif:
            self.avisos.append(Aviso("NIF_NO_ENCONTRADO", f"{len(sin_nif)} facturas", "NIF no encontrado en la factura. Sin él no se sabe si la operación es "
                                     "nacional o de fuera, y se ha tratado como nacional: " + "; ".join(f"{f.numero} {f.tercero}" for f in sin_nif) + ".", True))
        malos = sorted({(f.tercero, f.nif) for f in facturas if f.nif and (nif_valido(f.nif) is False or (nif_valido(f.nif) is None and f.zona == "ES"))})
        if malos:
            self.avisos.append(Aviso("CIF_DIGITO_CONTROL", f"{len(malos)} terceros", "El dígito de control no es correcto. Verificar antes del modelo 347: "
                                     + "; ".join(f"{n} ({c})" for n, c in malos) + ".", True))

    # --- facturas ---
    def factura(self, f):
        """Asiento de la factura. Si no se puede contabilizar con seguridad lanza ValueError y no deja rastro en el lote."""
        n_dudas, n_avisos, n_genericas, anticipos = len(self.dudas), len(self.avisos), len(self.genericas), dict(self.anticipos)
        try:
            return self._factura(f)
        except ValueError:
            del self.dudas[n_dudas:], self.avisos[n_avisos:], self.genericas[n_genericas:]
            self.anticipos = anticipos
            raise

    def _factura(self, f):
        divisa = f" ({euros(f.total_divisa)} {f.moneda} a {f.tasa})" if f.tasa else ""
        a = Asiento(f.fecha, f"Fra. {f.numero} {f.tercero}{divisa}", f.numero, f.hash, origen=f.fichero)
        n_dudas, n_genericas = len(self.dudas), len(self.genericas)
        if f.rectificativa and f.abono_positivo:
            self.avisa("ABONO_IMPORTES_POSITIVOS", f, "factura rectificativa con importes en positivo: se contabiliza como abono (al revés que una "
                       "factura normal). Confirmar que es una rebaja y no un aumento del importe.", True)
        if f.escaneada:
            self.avisa("ESCANEADO", f, f"documento escaneado; comprobar importes (base {euros(f.base)}, total {euros(f.total)}).")
        leido = f.total
        (self.gasto if f.tipo == "gasto" else self.ingreso)(f, a)
        if leido != f.total_doc and len(f.ivas) < 2:  # con varios tipos ya lo explica MULTIPLE_IVA
            self.avisa("TOTAL_NO_CUADRA", f, f"el total impreso es {euros(f.total_doc)}, pero base e impuestos suman {euros(leido)}. Puede faltar una línea por leer: revisar antes de contabilizar.", True)
        if not a.lineas or a.descuadre:
            raise ValueError(f"el asiento no cuadra (diferencia de {euros(abs(a.descuadre))} entre debe y haber): se aparta para no contabilizar algo erróneo")
        a.dudoso = len(self.dudas) > n_dudas or len(self.genericas) > n_genericas or any(v.critico and v.doc == f.numero for v in self.avisos)
        return a

    def regla(self, f):
        for texto in (norm(f.concepto), norm(f.tercero)):
            for r in REGLAS["gastos"]:
                if re.search(r["si"], texto) and not (r.get("inmovilizado") and f.base < REGLAS["umbral_inmovilizado"]):
                    return r
        return None

    def naturaleza(self, f):
        """«servicio» o «bien» según el concepto de una factura de fuera de la UE; None si no está claro."""
        texto = norm(f"{f.concepto} {f.notas}")
        servicio = re.search(REGLAS["extracomunitario"]["servicios"], texto)
        bien = re.search(REGLAS["extracomunitario"]["bienes"], texto)
        if bool(servicio) == bool(bien):
            return None
        return "servicio" if servicio else "bien"

    def cuenta_gasto(self, f):
        if f.zona == "EXTRA" and self.naturaleza(f) != "servicio":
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

    def cuenta_retencion(self, f):
        alquiler = "alquiler" in f.texto or "arrendamiento" in f.texto
        pistas = [f"alquileres {f.ret_pct}%", "alquiler"] if alquiler else [f"profesionales {f.ret_pct}%", f"{f.ret_pct}%"]
        return self.cuenta(f, "4751", *pistas)

    def autorrepercute(self, f, a, pct, tipo, motivo, abono=False):
        """IVA soportado y repercutido a la vez (inversión del sujeto pasivo)."""
        cuota = redondea(f.base * Decimal(pct) / 100)
        a.linea(self.cuenta_estricta(f, "472", "el IVA soportado con inversión del sujeto pasivo", *PISTAS_ISP), cuota)
        a.linea(self.cuenta_estricta(f, "477", "el IVA repercutido con inversión del sujeto pasivo", *PISTAS_ISP), CERO, cuota)
        accion = "se revierte el IVA autorrepercutido" if abono else "se autorrepercute el IVA"
        self.avisa(tipo, f, f"{motivo} {accion} del {pct}% ({euros(abs(cuota))}), deducible a la vez. Confirmar el tipo (se ha supuesto el {pct}%).", True)

    def isp_intracom(self, f, a, motivo):
        """Autorrepercusión de una compra a la UE. En un abono la base es negativa y las dos líneas cambian de columna."""
        cuota = redondea(f.base * Decimal("0.21"))
        a.linea(self.cuenta(f, "472", "intracom"), cuota)
        a.linea(self.cuenta(f, "477", "intracom", "isp"), CERO, cuota)
        self.avisa("ISP_INTRACOM", f, f"{motivo} IVA del 21% ({euros(abs(cuota))}), deducible a la vez. ¿Correcto? Incluir en el modelo 349.", True)

    def abono_de_fuera(self, f, a):
        """El abono de una compra sin IVA (de la UE, de fuera de la UE o con inversión del sujeto pasivo) deshace también el IVA que se autorrepercutió."""
        if f.zona == "UE":
            self.isp_intracom(f, a, "abono: se revierte el autorrepercutido,")
        elif f.zona == "EXTRA":
            naturaleza = self.naturaleza(f)
            if naturaleza == "servicio":
                self.autorrepercute(f, a, TIPO_ISP_POR_DEFECTO, "ISP_EXTRACOM", "abono de un servicio prestado desde fuera de la UE:", abono=True)
            elif naturaleza is None:
                self.avisa("IMPORTACION", f, "abono de un proveedor de fuera de la UE y el concepto no aclara qué es. ¿Es un servicio o un bien? Si es un "
                           "servicio, hay que revertir también el IVA autorrepercutido (472 y 477); si es un bien, revisar el DUA. No se ha revertido IVA.", True)
        elif ISP_TEXTO.search(f.texto):  # inversión del sujeto pasivo nacional
            if f.ivas:
                self.avisa("ISP_NACIONAL", f, "abono que indica inversión del sujeto pasivo pero lleva IVA: no se revierte nada en la 472 ni en la 477. "
                           "Revisar con el proveedor.", True)
            else:
                self.autorrepercute(f, a, TIPO_ISP_POR_DEFECTO, "ISP_NACIONAL", "abono de una operación con inversión del sujeto pasivo (sin IVA):", abono=True)

    def gasto(self, f, a):
        ter = self.tercero(f)
        if f.rectificativa:
            dev = self.cuenta(f, "608", "devoluc")
            a.linea(ter, -f.total)
            a.linea(dev, f.base)
            for pct, _, c in f.ivas:
                a.linea(self.cuenta_iva(f, pct), c)
            if f.retencion:
                a.linea(self.cuenta_retencion(f), CERO, f.retencion)
            self.abono_de_fuera(f, a)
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
            self.isp_intracom(f, a, "se autorrepercute")
        elif f.zona == "EXTRA":
            naturaleza = self.naturaleza(f)
            if naturaleza == "servicio":
                self.autorrepercute(f, a, TIPO_ISP_POR_DEFECTO, "ISP_EXTRACOM", "servicio prestado desde fuera de la UE (inversión del sujeto pasivo):")
            elif naturaleza == "bien":
                self.avisa("IMPORTACION", f, "factura extracomunitaria sin IVA. ¿Tienes el DUA? Hace falta para el IVA de importación y los aranceles.", True)
            else:
                self.avisa("IMPORTACION", f, "proveedor de fuera de la UE y el concepto no aclara qué es. ¿Es un servicio o un bien? Si es un servicio, se "
                           "autorrepercute el IVA; si es un bien, es una importación y hace falta el DUA para el IVA de importación y los aranceles. "
                           "Se ha contabilizado provisionalmente como bien.", True)
        elif ISP_TEXTO.search(f.texto):
            if ivas:
                self.avisa("ISP_NACIONAL", f, "indica inversión del sujeto pasivo pero lleva IVA repercutido: no se autorrepercute. Revisar con el proveedor.", True)
            else:
                self.autorrepercute(f, a, TIPO_ISP_POR_DEFECTO, "ISP_NACIONAL", "la factura aplica la inversión del sujeto pasivo (sin IVA):")
        if f.retencion:
            a.linea(self.cuenta_retencion(f), CERO, f.retencion)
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
        if f.suplidos:
            raise ValueError("la factura de venta incluye suplidos, que este motor no sabe contabilizar: hacerlo a mano")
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
        if f.recargo:  # el recargo de equivalencia se repercute en una 477
            a.linea(self.cuenta_estricta(f, "477", "el recargo de equivalencia", "recargo"), CERO, f.recargo)
        if f.retencion:  # la retención que nos practica el cliente es un pago a cuenta: 473 al debe
            a.linea(self.cuenta_estricta(f, "473", "las retenciones soportadas", f"{f.ret_pct}%", "irpf", "retencion"), f.retencion)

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
        if self.genericas:  # un solo aviso por ejecución: el mismo proveedor suele repetir en varias facturas
            grupos = defaultdict(list)
            for f, motivo, cuenta in self.genericas:
                grupos[motivo, cuenta].append(f.numero)
            self.avisos.append(Aviso("CUENTA_GENERICA", f"{len({id(f) for f, *_ in self.genericas})} facturas", "Se han usado cuentas genéricas. Dar de alta "
                                     "las subcuentas que faltan y relanzar: " + "; ".join(f"{motivo} → {cuenta} (fras. {', '.join(dict.fromkeys(n))})"
                                                                                  for (motivo, cuenta), n in grupos.items()) + ".", True))
        if self.dudas:
            vistos = {(f.numero, c): f for f, c in self.dudas}
            self.avisos.append(Aviso("CUENTA_DUDOSA", f"{len(vistos)} facturas", "Confirmar la cuenta asignada: "
                                     + "; ".join(f"{n} {f.tercero} → {c} {self.plan.cuentas[c]}" for (n, c), f in vistos.items()) + "."))
