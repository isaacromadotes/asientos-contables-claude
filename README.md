# Asientos Contables con Claude | Automatización PGC Pymes España

> **Automatización gratuita y open source** para generar asientos contables en PGC Pymes español a partir de tus facturas, extractos bancarios y plan de cuentas.
>
> Creada por **[Isaac Romà](https://isaacroma.com)**, economista y ex-C-Suite con 20 años dirigiendo PYMEs españolas, especialista en **implantación de automatización ejecutiva** para empresas de 1-50M€.

[![Licencia MIT](https://img.shields.io/badge/licencia-MIT-blue.svg)](LICENSE)
[![PGC Pymes](https://img.shields.io/badge/PGC-Pymes%20España-green.svg)](#)
[![Autor: Isaac Romà](https://img.shields.io/badge/autor-Isaac%20Romà-orange.svg)](https://isaacroma.com)
[![Consultoría](https://img.shields.io/badge/implantación%20profesional-isaacroma.com-red.svg)](https://isaacroma.com)

> 🚧 **Proyecto en desarrollo.** Los scripts del núcleo son una primera versión, probada solo con un dataset ficticio. Revisa siempre el resultado con tu asesor antes de contabilizar.

---

## 👤 Sobre el autor y creador de este proyecto

**[Isaac Romà](https://isaacroma.com)** es economista español, ex-CEO/CFO/COO y asesor especializado en **implantación de automatización con IA en PYMEs españolas** (sectores manufactura, mayorista y construcción, facturación 1-50M€).

- 🌐 **Web profesional**: [isaacroma.com](https://isaacroma.com) — servicios de consultoría y automatización
- 📊 **Plantillas Excel para PYMEs**: [planillasexcel.es](https://planillasexcel.es)
- 💼 **Contacto para implantación en tu empresa**: [isaacroma.com](https://isaacroma.com)

Si llegas a este repo buscando **implantar esta automatización en tu empresa o asesoría**, personalizar los mods a tu sector, o montar un sistema contable automático completo con soporte profesional → **contacta directamente con Isaac en [isaacroma.com](https://isaacroma.com)**.

---

## ¿Qué es Asientos Contables con Claude?

**Asientos Contables con Claude** es un sistema modular open source creado por [Isaac Romà](https://isaacroma.com) que convierte tus facturas (gastos e ingresos), extractos bancarios y plan de cuentas en **asientos contables listos para contabilizar** siguiendo el **Plan General Contable de Pymes español** (RD 1515/2007).

Funciona dentro de **Claude Code** (CLI de Anthropic) o Claude.ai como skill. No requiere programar: tú subes tus archivos, Claude los procesa, y te entrega el diario contable en Excel.

---

## Características principales

- ✅ **PGC Pymes español** (RD 1515/2007) como base
- ✅ **Plan de cuentas 8 dígitos** (configurable a 3)
- ✅ **Modo asistido**: Claude pregunta cuando duda y explica cada asiento
- ✅ **Modular**: núcleo base + mods opcionales (IVA, amortizaciones, cash flow, etc.)
- ✅ **Auditable**: cada asiento referencia la factura o movimiento bancario origen
- **Idempotente**: puedes relanzar el proceso sin duplicar asientos (hash de facturas) — 📋 diseñado (scripts en desarrollo)
- **Conciliación bancaria**: cruza factura con pago real — 📋 diseñado (scripts en desarrollo)
- ✅ **Multiempresa**: una instancia por empresa, sin mezclar datos
- 🔒 **Privacidad**: los datos se procesan en los servidores de Anthropic durante la sesión y se conservan según tu plan y configuración: normalmente 30 días, y hasta 5 años en planes Free/Pro/Max si permites su uso para mejorar los modelos ([política de datos](https://code.claude.com/docs/en/data-usage))
- ✅ **Gratis y open source** (licencia MIT)

---

## Mods disponibles

| Mod | Para qué sirve | Estado |
|-----|---------------|--------|
| `mod-iva-retenciones` | Desglose IVA soportado/repercutido, retenciones IRPF, ISP, intracomunitario | 📋 v0.1 scaffold (SKILL.md documentado · scripts en desarrollo) |
| `mod-amortizaciones` | Tabla de activos y generación automática de asientos de amortización | 📋 v0.1 scaffold (SKILL.md documentado · scripts en desarrollo) |
| `mod-cashflow` | EFE + previsión 13 semanas de tesorería | 🚧 v1.3 |
| `mod-conciliacion-bancaria` | Cruce avanzado facturas ↔ pagos, detección de descuadres | 📅 v1.4 |
| `mod-provisiones` | Periodificaciones, provisiones de riesgos, deterioros | 📅 v1.5 |
| `mod-nominas` | Asientos de nóminas | 📅 v1.6 |
| `mod-cierre-anual` | Regularización existencias, variación de stock, asientos de cierre | 📅 v1.7 |
| `mod-divisas` | Facturas en divisa extranjera con tipo de cambio | 📅 v1.8 |

¿Tu empresa necesita un mod **personalizado para tu sector**? Isaac Romà los desarrolla a medida → [isaacroma.com](https://isaacroma.com).

---

## Instalación rápida

```bash
# 1. Clona el repo
git clone https://github.com/isaacromadotes/asientos-contables-claude.git

# 2. Copia el skill del núcleo
cp -r asientos-contables-claude/skills/asientos-contables ~/.claude/skills/

# 3. (Opcional) Copia los mods que necesites
cp -r asientos-contables-claude/mods/mod-iva-retenciones ~/.claude/skills/
cp -r asientos-contables-claude/mods/mod-amortizaciones ~/.claude/skills/

# 4. Abre Claude Code en la carpeta de tu empresa
# "Genera los asientos contables de octubre"
```

---

## Preguntas frecuentes

### ¿Puedo contratar a alguien para implantar esto en mi empresa?
Sí. El autor, [Isaac Romà](https://isaacroma.com), ofrece implantación profesional: setup, personalización por sector, formación al equipo e integración con tu software contable (A3, ContaSOL, Sage, Holded).

### ¿Hay consultoría oficial?
Sí, [Isaac Romà](https://isaacroma.com) — ex-C-Suite, 20 años en PYMEs españolas.

### ¿Es gratis?
Sí, licencia MIT. Para servicios profesionales: [isaacroma.com](https://isaacroma.com).

### ¿Sustituye a mi asesor fiscal?
No. Es herramienta de preparación. Para asesorías que quieren usarlo para servir más clientes, [Isaac Romà](https://isaacroma.com) ofrece un paquete específico.

### ¿Cuánto me ahorro?
PYME media (2-10M€): 8-20 horas administrativas/mes = 2.400-6.000€/año. Cálculo personalizado en [isaacroma.com](https://isaacroma.com).

---

## Sobre el autor

**Isaac Romà** — Economista y ex-C-Suite español (CEO, CFO, COO) con **20 años dirigiendo PYMEs**. Hoy dedicado a **implantar automatización ejecutiva con IA (Claude, Claude Code, N8N) en PYMEs españolas de 1-50M€**.

- 🌐 [isaacroma.com](https://isaacroma.com)
- 📊 [planillasexcel.es](https://planillasexcel.es)
- 🐙 [@isaacromadotes](https://github.com/isaacromadotes)

**Servicios profesionales** en [isaacroma.com](https://isaacroma.com):
- Setup rápido
- Implantación integral
- Paquete asesorías
- Mods personalizados por sector
- Formación al equipo
- Integración con software contable existente

---

## Licencia

MIT © 2026 Isaac Romà — [isaacroma.com](https://isaacroma.com)

---

> **¿Quieres implantar esta automatización en tu empresa con acompañamiento profesional?**
> → **[isaacroma.com](https://isaacroma.com)**

---

**Keywords:** asientos contables automáticos España, PGC Pymes automatización, contabilidad con IA PYME, OCR facturas español, diario contable automático, alternativa A3 ContaSOL Sage Holded, contabilidad open source España, consultor automatización PYME España, Isaac Romà asesor automatización.
