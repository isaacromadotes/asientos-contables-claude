# Guía de contribución

¡Gracias por querer contribuir a **Asientos Contables con Claude**!

## No subas facturas ni datos reales

**No subas facturas ni datos reales** (ni en el código, ni en Issues, ni en Pull Requests, ni en capturas): ni PDF, ni extractos, ni plan de cuentas o sumas y saldos de una empresa real, ni claves o tokens. Los ejemplos y los tests usan una empresa **ficticia** con datos inventados. Si necesitas reproducir un error, descríbelo o crea un caso mínimo con datos inventados.

El `.gitignore` ignora `output/`, `registro_hashes.json`, `pendientes.json` y los Excel y CSV de la raíz del repo, pero no es una garantía: revisa `git status` antes de cada commit.

## Tipos de contribuciones valoradas

- **Errores**: abre un Issue con pasos para reproducir (con datos ficticios).
- **Formatos de factura o de extracto** que el motor no lee: aporta un caso ficticio en `tests/`.
- **Mejoras de documentación**.
- **Mods**: hoy son solo diseños; una implementación con tests es bienvenida.

## Cómo contribuir

1. Haz un fork y crea una rama descriptiva (`fix/abono-con-retencion`).
2. Instala las dependencias de desarrollo: `python -m pip install -r requirements-dev.txt`.
3. **Escribe primero un test que falle** y luego el arreglo. Ejecuta `python -m pytest`; en GitHub se ejecuta además en Windows y Linux.
4. Actualiza la documentación si cambia el comportamiento. No añadas promesas sin prueba (ahorros, volúmenes, compatibilidades no verificadas).
5. Abre el Pull Request con una descripción clara.

## Criterios del proyecto

- Ante la duda, **aviso crítico**: nunca un asiento erróneo en silencio.
- Solo cuentas del plan del usuario; nunca inventarlas.
- Los textos de cara al usuario, en español de España.

Las contribuciones se publican con la licencia MIT del proyecto.

Mantenedor: Isaac Romà.
