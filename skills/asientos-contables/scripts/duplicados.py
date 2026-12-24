"""Control de duplicados: hash de fichero, clave lógica de factura y registro entre ejecuciones."""
import hashlib
import json
from pathlib import Path

from comun import Aviso, solo_alnum


def sha256(datos):
    """Hash de un fichero (Path) o de un texto. Un texto nunca se trata como ruta: si es largo, el sistema da error."""
    if isinstance(datos, Path):
        datos = datos.read_bytes()
    elif isinstance(datos, str):
        datos = datos.encode("utf-8")
    return hashlib.sha256(datos).hexdigest()


class Registro:
    """Recuerda en qué período se contabilizó cada documento.

    Relanzar el mismo período lo regenera entero; un documento de otro período se omite.
    """

    def __init__(self, ruta, periodo):
        self.ruta, self.periodo = Path(ruta), periodo
        previo = json.loads(self.ruta.read_text("utf-8")) if self.ruta.exists() else {}
        self.previo = {h: p for h, p in previo.items() if p != periodo}
        self.actual = {}

    def ya_contabilizado(self, h):
        return self.previo.get(h)

    def anota(self, h):
        self.actual[h] = self.periodo

    def guarda(self):
        self.ruta.write_text(json.dumps({**self.previo, **self.actual}, indent=1, sort_keys=True), "utf-8")


def filtra_facturas(facturas, registro, avisos):
    """Quita repetidas: mismo fichero, o mismo emisor + número + importe aunque el PDF difiera."""
    vistas, salida = {}, []
    for f in facturas:
        clave = (f.tipo, solo_alnum(f.tercero), solo_alnum(f.numero), f.total)
        huella = sha256("|".join(map(str, clave)))
        periodo = registro.ya_contabilizado(f.hash) or registro.ya_contabilizado(huella)
        if periodo:
            avisos.append(Aviso("YA_CONTABILIZADA", f.numero, f"{f.fichero} ya se contabilizó en {periodo}; se omite."))
            continue
        if clave in vistas:
            igual = "fichero idéntico" if vistas[clave].hash == f.hash else "el PDF es distinto, pero coinciden emisor, número e importe"
            avisos.append(Aviso("DUPLICADA", f.numero, f"{f.tercero}: {f.fichero} repite {vistas[clave].fichero} "
                                f"({igual}). Solo se contabiliza una. ¿Correcto?", True))
            continue
        vistas[clave], f.huella = f, huella
        salida.append(f)
    return salida
