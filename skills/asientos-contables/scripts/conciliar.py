"""Cruza movimientos bancarios con facturas y genera sus asientos."""
import re
from pathlib import Path
from collections import defaultdict
from dataclasses import dataclass, field

from comun import CERO, Asiento, Aviso, columna, euros, filas_excel, importe, norm, redondea, solo_alnum, tokens
from divisas import DESVIO_MAXIMO

DIAS_TRASPASO = 5


@dataclass
class Partida:
    """Factura (o saldo de apertura) pendiente de cobro o pago."""
    numero: str
    tercero: str
    tipo: str
    cuenta: str
    total: object
    pendiente: object
    moneda: str = "EUR"
    total_divisa: object = None
    ivas: list = field(default_factory=list)  # (cuenta 477, cuota)
    texto: str = ""
    apertura: bool = False
    arrastrada: bool = False  # viene de pendientes.json (factura de un mes anterior aún sin cobrar o pagar)
    pagos: list = field(default_factory=list)

    @property
    def ref(self):
        nums = re.findall(r"\d+", self.numero)
        return nums[-1].lstrip("0") if nums else ""


def leer_mapeo(ruta):
    filas = filas_excel(ruta)
    cab = filas[0]
    ic, it, ip = columna(cab, "concepto"), columna(cab, "tipo"), columna(cab, "prioridad")
    icta, icon = columna(cab, "cuenta"), columna(cab, "contrapartida")
    reglas = []
    for n, f in enumerate(filas[1:], 2):
        if not f[ic]:
            continue
        patron = str(f[ic]).strip("| ")
        try:
            regla = re.compile(patron, re.I)
        except re.error as e:
            raise SystemExit(f"{Path(ruta).name}, regla de la fila {n}: «{patron}» no es una expresión regular válida ({e}). "
                             "Revisa los paréntesis y los símbolos como + * ? [ ] y corrígela.") from None
        reglas.append((int(f[ip] or 99), regla, norm(f[it]), re.findall(r"\d{3,}", f"{f[icta]} {f[icon]}")))
    return sorted(reglas, key=lambda r: r[0])


def leer_apertura(ruta):
    filas = filas_excel(ruta)
    cab = filas[0]
    ic, idesc = columna(cab, "codigo"), columna(cab, "descripcion")
    idb, ih = columna(cab, "saldo deudor", "debe"), columna(cab, "saldo acreedor", "haber")
    saldos = []
    for n, f in enumerate(filas[1:], 2):
        if not re.fullmatch(r"\d{3,}", str(f[ic]).strip()):
            continue
        try:
            saldos.append((str(f[ic]).strip(), str(f[idesc]), importe(f[idb]) - importe(f[ih])))
        except ValueError as e:
            raise SystemExit(f"{Path(ruta).name}, cuenta {str(f[ic]).strip()}: {e}. Corrige el importe y relanza.") from None
    return saldos


class Conciliador:
    def __init__(self, plan, mapeo, apertura, avisos, cambios):
        self.cambios, self.anomalas = cambios, []
        self.plan, self.mapeo, self.avisos = plan, mapeo, avisos
        self.partidas, self.comisiones, self.traspasos, self.reflejados = [], [], [], []
        self.apertura = apertura

    def avisa(self, tipo, doc, texto, critico=False):
        self.avisos.append(Aviso(tipo, doc, texto, critico))

    def carga(self, facturas, asientos, arrastradas=()):
        for f, a in zip(facturas, asientos):
            pref = ("400", "410") if f.tipo == "gasto" else ("430",)
            cuenta = next(c for c, *_ in a.lineas if c.startswith(pref))
            self.partidas.append(Partida(f.numero, f.tercero, f.tipo, cuenta, f.total, f.total, f.moneda, f.total_divisa,
                                         [(c, h - d) for c, d, h in a.lineas if c.startswith("477")], f.texto))
        self.partidas.extend(arrastradas)
        if arrastradas:
            self.avisa("PENDIENTE_ARRASTRADO", f"{len(arrastradas)} facturas", "Pendientes de cobro o pago del mes anterior (pendientes.json): "
                       + "; ".join(f"{p.numero} {p.tercero} {euros(p.pendiente)}" for p in arrastradas) + ".")
        repetidas = []
        for cuenta, desc, saldo in self.apertura:
            if not cuenta.startswith(("400", "410", "430")) or not saldo:
                continue
            refs = re.findall(r"\d{3,}", desc)
            igual = next((p for p in self.partidas if p.cuenta == cuenta and
                          (p.total == abs(saldo) or p.ref in [r.lstrip("0") for r in refs])), None)
            if igual and igual.arrastrada:  # el mismo saldo viene en sumas_saldos.xlsx: se cuenta una sola vez
                if igual.pendiente != abs(saldo):
                    self.avisa("APERTURA_DIFIERE", igual.numero, f"{igual.tercero}: en sumas_saldos.xlsx quedan {euros(abs(saldo))} y el mes anterior "
                               f"dejó {euros(igual.pendiente)} pendientes. Se usa el importe del mes anterior; revisar.", True)
                continue
            if igual:
                nota = "" if igual.total == abs(saldo) else f", aunque la factura es de {euros(igual.total)}"
                repetidas.append(f"{igual.numero} ({euros(abs(saldo))} en {cuenta}{nota})")
            elif refs:
                self.partidas.append(Partida(refs[-1], desc, "ingreso" if cuenta.startswith("430") else "gasto", cuenta,
                                             abs(saldo), abs(saldo), apertura=True))
        if repetidas:
            self.avisa("APERTURA_DUPLICADA", f"{len(repetidas)} facturas", "Están en los saldos de apertura y también en el lote, así que "
                       "contarían dos veces: " + "; ".join(repetidas) + ". ¿Quitar de la apertura?", True)

    def candidatas(self, m):
        """Partidas citadas en el concepto del movimiento; si no cita ninguna, por tercero."""
        cpto, plano = norm(m.concepto), solo_alnum(m.concepto)
        tipo = "gasto" if m.importe < 0 or "devol" in cpto else "ingreso"
        numeros = {n.lstrip("0") for n in re.findall(r"\d{3,}", cpto)}
        propias = [p for p in self.partidas if p.tipo == tipo and p.total > 0]
        def es_suyo(p):
            return bool(tokens(p.tercero) & tokens(m.concepto))
        exactas = [p for p in propias if len(solo_alnum(p.numero)) >= 6 and solo_alnum(p.numero) in plano]
        citadas = [p for p in propias if p.ref in numeros and es_suyo(p)]
        lista = list({id(p): p for p in exactas + citadas}.values())
        if lista:
            return lista
        if re.search(r"^comis", cpto):
            return []
        abiertas = [p for p in propias if es_suyo(p) and p.pendiente > 0]
        nombre = [p for p in abiertas if len(tokens(p.tercero) & tokens(m.concepto)) >= 2]
        return nombre if len(nombre) == 1 else []

    def cuenta_mapeo(self, m):
        """Cuentas de la regla de mapeo aplicable, estén o no en el plan."""
        sentido = "pago" if m.importe < 0 else "cobro"
        for _, patron, tipo, cuentas in self.mapeo:
            if patron.search(m.concepto) and sentido in tipo:
                return cuentas
        return []

    def movimiento(self, m, movs):
        a = Asiento(m.fecha, m.concepto, m.doc, m.hash, origen=m.banco)
        cpto, imp = norm(m.concepto), abs(m.importe)

        def cierra(*lineas):
            """Banco contra las líneas dadas como (cuenta, importe a favor del sentido del movimiento)."""
            a.linea(m.cuenta, m.importe)
            for cuenta, x in lineas:
                a.linea(cuenta, x if m.importe < 0 else -x)
            return a

        cuentas = self.cuenta_mapeo(m)
        if cuentas and all(c.startswith("572") for c in cuentas):
            return self.solo_bancos(m, movs, a, cuentas, cierra)

        cand = self.candidatas(m)
        if cand and "devol" in cpto and m.importe > 0:
            p = cand[0]
            p.pendiente += imp
            self.avisa("DEVOL_RECIBO", p.numero, f"{p.tercero}: recibo de {euros(imp)} devuelto el {m.fecha:%d/%m/%Y}. Se revierte el pago y la "
                       "factura vuelve a quedar pendiente. ¿Se ha vuelto a pagar?", True)
            return cierra((p.cuenta, imp))
        if cand:
            return self.cancela(m, a, cand, cpto, imp, cierra)

        otras = [c for c in cuentas if not c.startswith("572")]
        fuera = [c for c in otras if c not in self.plan]
        if fuera:
            self.avisa("CUENTA_FUERA_DEL_PLAN", m.doc, f"«{m.concepto}» ({euros(m.importe)}): el mapeo usa {', '.join(fuera)}, que no está en el plan. "
                       "No se ha contabilizado.", True)
            return None
        if not otras:
            self.avisa("PENDIENTE_REVISION", m.doc, f"«{m.concepto}» ({euros(m.importe)}) sin factura ni regla de mapeo. No se ha contabilizado.", True)
            return None
        if len(otras) > 1:
            a.dudoso = True
            self.avisa("SIN_DESGLOSE", m.doc, f"«{m.concepto}» ({euros(imp)}) mezcla {' y '.join(otras)} y el extracto no lo separa. Se lleva todo a "
                       f"{otras[0]} hasta tener el cuadro de amortización o la liquidación.", True)
        elif otras[0].startswith(("40", "41", "43")):
            a.dudoso = True
            self.avisa("PAGO_SIN_FACTURA", m.doc, f"«{m.concepto}» ({euros(m.importe)}) no corresponde a ninguna factura del lote.", True)
        if "comis" in cpto and (igual := next((c for c in self.comisiones if c[1] == imp and tokens(c[0]) & tokens(m.concepto)), None)):
            a.dudoso = True
            self.avisa("COMISION_DOBLE", m.doc, f"«{m.concepto}» cobra {euros(imp)}, justo lo que ya se descontó en «{igual[0]}». ¿Reclamar al banco?", True)
        return cierra((otras[0], imp))

    def solo_bancos(self, m, movs, a, cuentas, cierra):
        otro = next((c for c in cuentas if c != m.cuenta), None)
        if otro is None:  # el mapeo lo marca como error del propio banco
            par = next((x for x in movs if x.banco == m.banco and x.importe == -m.importe and x is not m
                        and re.search(r"erron|rectific", norm(x.concepto))), None)
            if par and m.importe < 0:
                self.avisa("CARGO_COMPENSADO", m.doc, f"cargo erróneo de {euros(-m.importe)} compensado el {par.fecha:%d/%m/%Y}. Efecto neto cero.")
            elif not par:
                self.avisa("CARGO_ERRONEO", m.doc, f"«{m.concepto}» ({euros(m.importe)}) sin su compensación. Reclamar al banco.", True)
            return cierra((self.plan.busca("626", "bancario")[0], abs(m.importe)))
        espejo = next((x for x in movs if x.cuenta == otro and x.importe == -m.importe and abs((x.fecha - m.fecha).days) <= DIAS_TRASPASO), None)
        if espejo:
            if espejo.hash in self.traspasos:
                self.reflejados.append(m.hash)
                return None  # ya contabilizado desde el otro banco
            self.traspasos.append(m.hash)
        else:
            a.dudoso = True
            self.avisa("TRASPASO_SIN_CONTRAPARTIDA", m.doc, f"«{m.concepto}» ({euros(m.importe)}) no aparece en el extracto de {self.plan.cuentas[otro]}. "
                       "El saldo contable de esa cuenta no cuadrará con el banco hasta aclararlo.", True)
        return cierra((otro, abs(m.importe)))

    def cancela(self, m, a, cand, cpto, imp, cierra):
        numeros = ", ".join(p.numero for p in cand)
        pdte = sum((p.pendiente for p in cand), CERO)
        dif = pdte - imp  # >0: se paga o cobra de menos
        cobro = m.importe > 0
        cuenta = cand[0].cuenta

        def salda():
            for p in cand:
                p.pagos.append((m.doc, p.pendiente))
                p.pendiente = CERO

        if len(cand) > 1:
            resto = imp
            for p in sorted(cand, key=lambda p: not p.apertura):
                aplicado = min(resto, p.pendiente)
                p.pendiente -= aplicado
                resto -= aplicado
            detalle = " + ".join(f"{p.numero} ({euros(p.total)}{', apertura' if p.apertura else ''})" for p in cand)
            cola = "Cuadra exacto." if not dif else f"Diferencia sin pagar: {euros(dif)}." if dif > 0 else f"Pagado de más: {euros(-dif)}."
            self.avisa("PAGO_AGRUPADO", numeros, f"un pago de {euros(imp)} cubre {detalle}. {cola} ¿Descomponer así?", True)
            a.dudoso = True
            return cierra((cuenta, imp))
        p = cand[0]
        if not dif:
            salda()
            return cierra((cuenta, imp))
        pct = abs(dif) * 100 / p.total
        if p.pendiente == p.total:
            if cobro and "confirming" in cpto and 0 < pct <= 5 and dif > 0:
                salda()
                self.comisiones.append((m.concepto, dif))
                self.avisa("CONFIRMING", p.numero, f"{p.tercero}: anticipo de {euros(imp)} sobre {euros(p.total)}; {euros(dif)} de comisión.")
                return cierra((cuenta, p.total), (self.plan.busca("626", "confirming", "bancario")[0], -dif))
            if p.moneda != "EUR":
                salda()
                positiva = (dif < 0) if cobro else (dif > 0)
                cta = self.plan.busca("768" if positiva else ("668", "664"), "cambio")[0]
                self.avisa("DIFERENCIA_CAMBIO", p.numero, f"{p.tercero}: {euros(p.total_divisa)} {p.moneda} = {euros(p.total)} en la factura y {euros(imp)} en el banco; "
                           f"diferencia {'positiva' if positiva else 'negativa'} de {euros(abs(dif))}.")
                oficial = self.cambios.tipo(p.moneda, m.fecha)
                if oficial and abs(imp - p.total_divisa / oficial) * 100 > DESVIO_MAXIMO * p.total_divisa / oficial:
                    a.dudoso = True
                    self.anomalas.append(f"{p.numero}: el banco aplica {p.total_divisa / imp:.4f} {p.moneda}/€ y el oficial es {oficial} "
                                         f"({euros(abs(imp - redondea(p.total_divisa / oficial)))} de desvío)")
                return cierra((cuenta, p.total), (cta, -dif))
            if cobro and dif > 0 and pct <= 5 and re.search(r"\bpp\b|pronto pago", f"{cpto} {p.texto}"):
                salda()
                ivas = [(cta, redondea(cuota * dif / p.total)) for cta, cuota in p.ivas]
                self.avisa("PRONTO_PAGO", p.numero, f"{p.tercero}: descuento de {euros(dif)} ({pct:.2f}%), con {euros(sum(c for _, c in ivas))} de IVA. "
                           "Hay que emitir factura rectificativa para poder minorar el IVA repercutido.")
                return cierra((cuenta, p.total), (self.plan.busca("706", "pronto pago")[0], sum((c for _, c in ivas), CERO) - dif),
                              *((cta, -c) for cta, c in ivas))
        previo = p.total - p.pendiente
        p.pagos.append((m.doc, imp))
        p.pendiente -= imp
        if dif > 0:
            self.avisa("COBRO_PARCIAL" if cobro else "PAGO_PARCIAL", p.numero, f"{p.tercero}: {euros(imp)} de {euros(p.total)}. Quedan {euros(dif)}.")
        else:
            a.dudoso = True
            self.avisa("EXCESO", p.numero, f"{p.tercero}: con este movimiento suman {euros(previo + imp)} y la factura es de {euros(p.total)}. Sobran {euros(-dif)}. "
                       "Posible pago duplicado: reclamar la devolución.", True)
        return cierra((cuenta, imp))

    def pendientes(self, cierre):
        if self.anomalas:
            self.avisa("CAMBIO_ANOMALO", f"{len(self.anomalas)} operaciones", f"Se alejan más de un {DESVIO_MAXIMO}% del tipo oficial: "
                       + "; ".join(self.anomalas) + ". ¿Es correcto el importe del banco o de la factura?", True)
        abiertas = [p for p in self.partidas if p.pendiente > 0 and p.total > 0]
        for p in abiertas:
            if p.tipo == "ingreso" and "moros" in norm(self.plan.cuentas[p.cuenta]):
                self.avisa("CLIENTE_MOROSO", p.numero, f"{p.tercero}: {euros(p.pendiente)} sin cobrar a {cierre:%d/%m/%Y}. "
                           "Vigilar vencimiento; el deterioro es deducible a los 6 meses.")
        for tipo, rotulo in (("ingreso", "cobro"), ("gasto", "pago")):
            l = [f"{p.numero} {p.tercero} {euros(p.pendiente)}" for p in abiertas if p.tipo == tipo]
            if l:
                self.avisa(f"PENDIENTE_{rotulo.upper()}", f"{len(l)} facturas", f"Sin {rotulo} a {cierre:%d/%m/%Y}: " + "; ".join(l) + ".")


def cuadre_bancos(movs, asientos, apertura):
    """[(banco, saldo del extracto, saldo contable)]"""
    ini = defaultdict(lambda: CERO, {c: s for c, _, s in apertura})
    salida = []
    for cuenta in dict.fromkeys(m.cuenta for m in movs):
        ultimos = [m for m in movs if m.cuenta == cuenta]
        libro = ini[cuenta] + sum((d - h for a in asientos for c, d, h in a.lineas if c == cuenta), CERO)
        salida.append((ultimos[-1].banco, ultimos[-1].saldo, libro))  # saldo None si el extracto no trae saldo
    return salida
