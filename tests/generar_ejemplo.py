"""Genera ejemplos/empresa-ficticia/: una empresa INVENTADA con 6 facturas de diseños distintos y un extracto.

Nada de esto procede de datos reales ni del dataset privado de validación. Uso (desde la raíz del repo):
    python tests/generar_ejemplo.py
Necesita reportlab (requirements-dev.txt).
"""
import shutil
import sys
from decimal import Decimal
from pathlib import Path

import openpyxl

AQUI = Path(__file__).resolve().parent
RAIZ = AQUI.parent
sys.path.insert(0, str(AQUI))
sys.path.insert(0, str(RAIZ / "skills" / "asientos-contables" / "scripts"))

from helpers import cif, eur, extracto, fra_estandar, fra_libre, fra_tabla, libro  # noqa: E402

DESTINO = RAIZ / "ejemplos" / "empresa-ficticia"
MI_NOMBRE, MI_NIF = "Cerámicas Valdelomar SL", cif("B", "9912345")
ARCILLAS, N_ARCILLAS = "Arcillas del Henares SL", cif("B", "9923456")
ELECTRA, N_ELECTRA = "Electra Mediterránea SA", cif("A", "9934567")
DELTA, N_DELTA = "Diseño y Libros Delta SL", cif("B", "9945678")
GESTORIA, N_GESTORIA = "Gestoría Ortega y Pérez SLP", cif("B", "9956789")
HOTEL, N_HOTEL = "Hotel Casa Mirador SA", cif("A", "9967890")

CUENTAS_PROPIAS = {  # sustituyen a las filas de ejemplo de la plantilla
    "40000001": (ARCILLAS, N_ARCILLAS), "40000003": (ELECTRA, N_ELECTRA), "40000004": (DELTA, N_DELTA), "40000005": (GESTORIA, N_GESTORIA),
    "43000001": (HOTEL, N_HOTEL),
}


def plan():
    filas = [list(f) for f in openpyxl.load_workbook(RAIZ / "plantillas" / "plan_cuentas.xlsx").worksheets[0].iter_rows(values_only=True)]
    cab, cuerpo = filas[0], [f for f in filas[1:] if f[0] not in CUENTAS_PROPIAS and f[0] not in ("40000001", "43000001")]
    nuevas = [[c, n, c[0], "Pasivo" if c[0] == "4" and c < "43" else "Activo", c[:3], f"CIF {nif}"] for c, (n, nif) in CUENTAS_PROPIAS.items()]
    return [cab] + sorted(cuerpo + nuevas, key=lambda f: f[0])


def main():
    if DESTINO.exists():
        shutil.rmtree(DESTINO)
    for d in ("gastos", "ingresos", "extractos"):
        (DESTINO / d).mkdir(parents=True)
    libro(DESTINO / "plan_cuentas.xlsx", plan())
    shutil.copy(RAIZ / "plantillas" / "mapeo_bancos.xlsx", DESTINO / "mapeo_bancos.xlsx")
    libro(DESTINO / "sumas_saldos.xlsx", [("Código cuenta", "Descripción", "Debe acum.", "Haber acum.", "Saldo deudor", "Saldo acreedor"),
                                          ("Fecha partida:", "01/10/2026", None, None, None, None), (None,) * 6,
                                          ("57200001", "Banco Santander c/c", 0, 0, 20000, 0), ("10000000", "Capital social", 0, 0, 0, 20000)])
    (DESTINO / "empresa.json").write_text(f'{{"nif": "{MI_NIF}", "nombre": "{MI_NOMBRE}"}}\n', "utf-8")

    # Diseño 1: el del dataset original (Emisor / Receptor en dos columnas)
    _, t1 = fra_estandar(DESTINO / "gastos" / "f1_arcillas.pdf", "A-2026-118", "02/10/2026", ARCILLAS, N_ARCILLAS, MI_NOMBRE, MI_NIF,
                         "Compra de arcilla y esmaltes (materia prima)", "1850.00")
    # Diseño 2: sin «Emisor/Receptor», C.I.F., I.V.A., importe total, vencimiento antes de la fecha y fecha en letra
    _, t2 = fra_libre(DESTINO / "gastos" / "f2_electricidad.pdf", "E-5521", "3 de octubre de 2026", "03/11/2026", ELECTRA, N_ELECTRA, MI_NOMBRE, MI_NIF,
                      "Suministro eléctrico del taller, septiembre", "412.60")
    # Diseño 3: «Proveedor» / «Cliente», tabla de base, tipo y cuota con dos tipos de IVA, «Total a pagar»
    _, t3, _ = fra_tabla(DESTINO / "gastos" / "f3_diseno_libros.pdf", "D-0457", "06/10/2026", DELTA, N_DELTA, MI_NOMBRE, MI_NIF,
                         "Diseño del catálogo y libros de consulta", [(21, "600.00"), (4, "120.00")])
    # Diseño 1 con retención de IRPF
    _, t4 = fra_estandar(DESTINO / "gastos" / "f4_gestoria.pdf", "G-2026-0310", "07/10/2026", GESTORIA, N_GESTORIA, MI_NOMBRE, MI_NIF,
                         "Honorarios de asesoría fiscal del tercer trimestre", "300.00", ret_pct=15)
    # Venta en el diseño sin «Emisor/Receptor»
    _, tv1 = fra_libre(DESTINO / "ingresos" / "v1_venta_hotel.pdf", "V-2026-041", "8 de octubre de 2026", "07/11/2026", MI_NOMBRE, MI_NIF, HOTEL, N_HOTEL,
                       "Venta de vajilla de cerámica artesanal", "2400.00")
    # Abono (rectificativa) con importes en negativo
    _, tv2 = fra_estandar(DESTINO / "ingresos" / "v2_abono_hotel.pdf", "V-2026-R03", "22/10/2026", MI_NOMBRE, MI_NIF, HOTEL, N_HOTEL,
                          "Abono parcial por piezas defectuosas de la factura V-2026-041", "150.00", rectificativa=True, signo=-1)

    saldo, filas = Decimal("20000"), []
    for fecha, concepto, imp in [("05/10/2026", "TRANSFERENCIA Arcillas del Henares fra A-2026-118", -t1),
                                 ("09/10/2026", "TRANSFERENCIA Gestoria Ortega fra G-2026-0310", -t4),
                                 ("12/10/2026", "TRANSFERENCIA Hotel Casa Mirador fra V-2026-041", tv1),
                                 ("20/10/2026", "RECIBO Electra Mediterranea fra E-5521", -t2),
                                 ("30/10/2026", "COMISION MANT CUENTA", Decimal("-6.00"))]:
        saldo += imp
        filas.append((fecha, concepto, eur(imp), eur(saldo)))
    extracto(DESTINO / "extractos" / "santander_octubre.csv", filas)
    print("Generado", DESTINO)


if __name__ == "__main__":
    main()
