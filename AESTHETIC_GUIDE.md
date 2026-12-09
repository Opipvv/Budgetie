# Guía estética — Gastos CLP (estilo Apple / iOS)

Este archivo mantiene la dirección visual de la app. Cualquier cambio futuro en la UI debe respetarlo.

## Dirección (5 líneas)

- **Product.** Tracker de gastos personales en pesos chilenos, para abrir desde el iPhone y ver adónde va el dinero del mes.
- **Character.** exacto, serio, un poco cálido. Nada de "clean", "modern", "minimal".
- **World.** Noche, pantalla de iPhone, tinta sobre recibo, interfaz nativa de iOS.
- **Moments.** El gráfico de torta del desglose (una rebanada con el único color de acento, el resto en neutros oscuros) y el número grande del total del mes.
- **Signature.** El chip de pago (Débito/Crédito) como keycap pequeño y plano, nunca un pill brillante.

## Colores (rampa iOS dark)

| Rol | Token | Valor | Uso |
|-----|-------|-------|-----|
| Fondo | `--color-bg` | `#0b0d14` | Fondo de la página |
| Surface | `--color-surface` | `#11141c` | Inputs, selects, fondos elevados |
| Card | `--color-card` | `#11141c` | Tarjetas, filas de lista |
| Raised | `--color-raised` | `#1a1e28` | Estados activos, focus |
| Texto primario | `--color-text` | `#eef0f5` | Títulos, montos, texto principal |
| Texto secundario | `--color-text-secondary` | `#a3a9b8` | Labels, leyendas |
| Texto muted | `--color-text-muted` | `#7a8296` | Meta, captiones, lugar de notas |
| Acento | `--color-accent` | `#e5484d` | Botón primario, borde de pestaña activa, rebanada principal de la torta, keycap Crédito |
| Acento hover | `--color-accent-hover` | `#c43a40` | Hover del botón primario |
| Borde | `--color-border` | `rgba(238, 240, 245, 0.08)` | Hairlines (8% opacidad) |

**Regla:** un solo acento. Todo lo demás es neutro oscuro. No hay gradientes, no hay glows, no hay bordes de color.

## Tipografía

- Interfaz: `system-ui, -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif` (San Francisco en iPhone/macOS, Segoe en Windows).
- Mono para meta, cifras y labels pequeños: `ui-monospace, SFMono-Regular, Menlo, Monaco, Consolas, monospace`.
- Pesos: 400 y 500 únicamente. Máximo 600 para énfasis raro.
- No mayúsculas con tracking (sentence case). Sin itálicas para énfasis.
- Números: `tabular-nums` y un solo formato (puntos de miles, sin decimales en CLP).

## Componentes

### Botón primario
- Fondo acento (`#e5484d`), texto oscuro (`#0b0d14`), borde redondeado 10px, padding 12px 24px, texto 14px peso 500.
- Hover: `#c43a40`.

### Botón secundario / delete
- Fondo transparente, texto muted, sin relleno. Hover: acento.

### Tabs (pestañas)
- Segmented control sobre una línea de pelo (`border-bottom`).
- Activo: borde inferior acento, texto primario.
- Inactivo: texto muted, borde transparente.

### Inputs y selects
- Fondo surface (`#11141c`), borde hairline, texto primario, radio 10px, padding 8px 12px.
- Focus: outline acento 2px, borde transparente.

### Keycap (chip Débito/Crédito)
- Texto mono 11px, borde hairline, fondo surface, radio 6px.
- Crédito: borde acento, texto acento, fondo acento al 10%.

### Tarjetas (stat cards)
- Fondo card, borde hairline, radio 10px, padding 16px.
- Número grande + moneda (`CLP`) pequeña al lado, no debajo.

### Gráfico de torta
- Una rebanada con acento, el resto en neutro oscuro (`#232630`).
- Leyenda: punto de color igual a la rebanada, categoría, método de pago, monto y porcentaje.

## Espaciado (4px grid)

- Dentro de controles: 4 a 12px.
- Entre filas de una lista: 8px.
- Entre grupos: 16 a 24px.
- Entre secciones: 32 a 64px.
- Altura de filas: 36px (compacto) o 40px (touch).
- Contenedor máximo: 720px, centrado, márgenes 16px.

## Layout

- Dropdown de mes en el header a la izquierda, total del mes (número grande) a la derecha.
- Tres pestañas: Desglose, Agregar gasto, Total del mes.
- Todo móvil primero (iPhone), proporcional en desktop.

## Cómo mantener

1. Cualquier color nuevo debe ir en `:root` como token. Nunca colores sueltos en reglas sueltas.
2. Nunca agregar un segundo acento. Si se necesita un color semántico (éxito, error), usarlo solo para significado, no para decoración.
3. Mantener los pesos de fuente en 400/500. No subir a 700+.
4. Los montos en CLP siempre con `fmtCLPNumber` (puntos de miles, sin decimales).
5. Antes de cambiar algo visual, revisar este archivo y actualizarlo si la decisión cambia.

## Archivos relacionados

- `static/style.css` — implementación de tokens y componentes.
- `static/app.js` — lógica de formateo de montos y navegación de meses.
- `app.py` — backend (sin cambios visuales).
