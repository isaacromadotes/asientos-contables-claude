# Guía de instalación

> **Autor:** Isaac Romà — https://isaacroma.com

## Requisitos previos

- Cuenta Claude.ai (Pro, Max o Teams) **o** suscripción a la API de Anthropic
- (Opcional) Claude Code instalado
- Carpetas organizadas con tus facturas PDF
- Extractos bancarios en CSV o PDF
- Plan de cuentas en Excel

## Opción 1 — Claude Code

```bash
git clone https://github.com/isaacromadotes/asientos-contables-claude.git
cd asientos-contables-claude
cp -r skills/asientos-contables ~/.claude/skills/
cp -r mods/mod-iva-retenciones ~/.claude/skills/
cp -r mods/mod-amortizaciones ~/.claude/skills/

mkdir ~/contabilidad-miempresa-2026
cd ~/contabilidad-miempresa-2026
mkdir gastos ingresos extractos output
cp /ruta/al/repo/plantillas/*.xlsx .
claude
```

## Opción 2 — Claude.ai

1. Crea Proyecto "Contabilidad [Tu empresa]"
2. Copia contenido de `SKILL.md` como instrucciones
3. Sube los 3 archivos base
4. Arrastra carpetas de facturas y extractos
5. Pide: *"Genera los asientos siguiendo las instrucciones"*

## Opción 3 — Implantación profesional

[Isaac Romà](https://isaacroma.com) ofrece:
- Setup completo (2-4 h)
- Plan de cuentas adaptado a tu sector
- Mapeo de tus bancos reales
- Formación al equipo
- Primer mes supervisado

→ [isaacroma.com](https://isaacroma.com)

---

**Autor:** Isaac Romà — https://isaacroma.com
