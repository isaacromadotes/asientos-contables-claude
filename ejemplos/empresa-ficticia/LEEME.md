# Empresa ficticia de ejemplo

**Todo es inventado**: la empresa (Cerámicas Valdelomar SL), sus proveedores, sus clientes, los NIF y los importes. Sirve para probar el motor y para los tests. No se ha copiado nada de datos reales.

Se genera con `python tests/generar_ejemplo.py` (necesita `reportlab`, de `requirements-dev.txt`).

## Contenido

| Archivo | Qué prueba |
|---------|-----------|
| `gastos/f1_arcillas.pdf` | Diseño con «Emisor» y «Receptor» en dos columnas |
| `gastos/f2_electricidad.pdf` | Sin «Emisor/Receptor», con «C.I.F.», «I.V.A.» e «Importe total»; vencimiento antes de la fecha de factura y fecha en letra |
| `gastos/f3_diseno_libros.pdf` | «Proveedor»/«Cliente», tabla de base, tipo y cuota con IVA del 21 % y del 4 %, «Total a pagar» |
| `gastos/f4_gestoria.pdf` | Honorarios con retención de IRPF del 15 % |
| `ingresos/v1_venta_hotel.pdf` | Venta en el diseño sin «Emisor/Receptor» (se distingue al cliente por el NIF de `empresa.json`) |
| `ingresos/v2_abono_hotel.pdf` | Abono (factura rectificativa) con importes en negativo |
| `extractos/santander_octubre.csv` | Pagos, un cobro, un recibo y una comisión; el saldo cuadra |

## Ejecutarlo

```bash
python skills/asientos-contables/scripts/main.py ejemplos/empresa-ficticia --salida ejemplos/empresa-ficticia/output --cierre 2026-10-31
```

Resultado esperado: 11 asientos, el banco cuadra y un único aviso crítico (`MULTIPLE_IVA` de la factura D-0457, que lleva dos tipos de IVA). La carpeta `output/` no se sube al repositorio.
