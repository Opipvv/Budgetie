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
| Card | `--color-card` | `#1a1e26` | Hojas, modales, toast |
| Raised | `--color-raised` | `#1a1e28` | Estados activos, focus |
| Texto primario | `--color-text` | `#eef0f5` | Títulos, montos, texto principal |
| Texto secundario | `--color-text-secondary` | `#a3a9b8` | Labels, leyendas |
| Texto muted | `--color-text-muted` | `#8b93a7` | Meta, captiones, lugar de notas (≥5.4:1 sobre card/surface/bg) |
| Acento | `--color-accent` | `#e5484d` | Botón primario, borde de pestaña activa, rebanada principal de la torta, keycap Crédito |
| Acento hover | `--color-accent-hover` | `#c43a40` | Hover del botón primario |
| Tinta sobre acento | `--color-accent-ink` | `#0b0d14` | Texto del botón primario, check marcado, `::selection` |
| Acento suave | `--color-accent-soft` | `rgba(229, 72, 77, 0.10)` | Fondo del keycap Crédito |
| Foco | `--color-focus` | `#a3a9b8` | Anillo de foco plateado metálico (= `--color-text-secondary`); el foco ya no usa el acento rojo |
| Borde | `--color-border` | `rgba(238, 240, 245, 0.08)` | Hairlines (8% opacidad) |
| Borde fuerte | `--color-border-strong` | `rgba(238, 240, 245, 0.14)` | Botón fantasma, toast |
| Borde de campo | `--color-field-edge` | `rgba(238, 240, 245, 0.4)` | Inputs y selects (3.4:1 sobre el fondo) |
| Scrim | `--color-scrim` | `rgba(0, 0, 0, 0.62)` | Fondo del modal (sin blur) |
| Sombra | `--color-shadow` | `rgba(0, 0, 0, 0.55)` | Sombra de modal (8px/20px) y toast (6px/16px) |

**Regla:** un solo acento (`--color-accent: #e5484d`). Los gradientes y shaders WebGL (como `metal-fx`) están permitidos siempre que no introduzcan un segundo color de acento visible fuera del bloque designado. Los glows y sombras CSS están permitidos dentro de los límites de los tokens `--color-shadow` y `--color-focus`, siempre que no simulen relieves ni luz falsa fuera de los componentes designados.

**Profundidad:** Las filas se separan con hairline (`--color-border`); los contenedores (listas, resumen, exportación, tendencia, presupuesto) usan borde `--color-border-strong` como filo metálico y, donde aplica, highlight superior inset con el mismo token. Se permiten sombras CSS y efectos `metal-fx` en componentes interactivos (focus, hover, modales), siempre dentro de la rampa de tonos oscuros.

## Radios

- `--radius-sm` 6px: keycap y checkbox.
- `--radius-md` 10px: controles (inputs, botones, select, toast).
- `--radius-lg` 16px: contenedores (listas agrupadas, stat cards, modal, export bar).

## Tipografía

- Interfaz: `system-ui, -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif` (San Francisco en iPhone/macOS, Segoe en Windows).
- Mono solo para cifras y meta (montos, fechas, porcentajes, `recurring-meta`). Labels, títulos de panel y totales van en la fuente de sistema.
- Pesos: 400 y 500 únicamente. Máximo 600 para énfasis raro.
- No mayúsculas con tracking (sentence case). Sin itálicas para énfasis.
- Números: `tabular-nums` y un solo formato (puntos de miles, sin decimales en CLP).

## Componentes

### Botón primario
- Fondo acento (`#e5484d`), texto oscuro (`#0b0d14`), borde redondeado 10px, padding 12px 24px, texto 14px peso 500.
- Hover: `#c43a40`.

### Efecto metal (metal-fx)
- WebGL con `metal-fx` en la UI: el botón "Guardar gasto" usa `preset="chromatic"` (arcoíris, aislado para no robar atención), y las 4 tarjetas `.stat-card` del resumen usan `preset="silver"` (plateado monocromo). Los títulos `h2.panel-title` son texto plano; `MetalText` no se usa.
- Props fijas: `theme="dark"` (la app siempre es oscura). `disableGlow` es opcional: se omite cuando el efecto plateado sutil es el objetivo. `strength` y `variant` según el caso de uso.
- **Alcance:** solo el botón CTA y el bloque `.stat-row` usan `MetalFx`. Los diálogos no: el contenido flex centrado de la librería encoge layouts de un hijo y rompe los de varios (formulario + lista lado a lado); en modales el lenguaje metálico va por CSS (borde fuerte + filo inset en `.modal`). Las etiquetas de las tabs son texto plano: envolver texto en `MetalFx` crea cajas claras sobre las letras. No se permite `preset="gold"` (segundo acento) fuera de la sección de keycap.
- **Contrato del wrapper:** los hijos quedan `background: transparent !important`; la superficie visible la lleva el wrapper con `width: "100%"` (en el CTA: `background: "var(--color-accent)"`, si no la píldora queda negra). El shader genera el efecto líquido según el preset: monocromo plateado (`silver`) o gradient cromático (`chromatic`), este último aislado en el bloque de CTA.
- El metal emplea shaders WebGL: no es un gradiente CSS plano, es un efecto controlado. El hook `useMetalBend` añade dentado cursor‑driven opcional, permitido cuando el enfoque interactivo así lo requiera.

### Botón secundario / delete
- Ghost: fondo transparente, borde `--color-border-strong`, filo superior inset, texto secundario. Hover: fondo raised, texto primario, borde `--color-text-secondary`.
- Delete/secondary icon: fondo transparente, texto muted, sin relleno. Hover: acento (delete) o texto primario (edit).

### Tabs (pestañas)
- Segmented control estilo iOS: track sobre `--color-surface` con borde `--color-border-strong`, radio 16px y filo superior inset; etiquetas en texto plano.
- Activo: píldora `--color-raised` con filo superior y sombra mínima, texto primario.
- Inactivo: texto muted, fondo transparente.

### Inputs y selects
- Fondo card (`#1a1e26`), borde `--color-field-edge` (3.4:1 sobre el fondo), filo superior inset `--color-border-strong`, texto primario, radio 10px, padding 12px 16px.
- Focus: outline plateado metálico `--color-focus` 3px con offset 2px + `box-shadow` 1px en el mismo token (o bien `MetalFx preset="silver" theme="dark" disableGlow strength={0.05}` envolviendo el input). El foco no usa `--color-accent` (rojo). Se permite `innerShadow` CSS con el token `--color-shadow`.
- Error: texto inline bajo el campo (`--color-accent`, 12px, `role="alert"`) + `aria-invalid`/`aria-describedby` + foco al campo inválido al enviar; el error se limpia al corregir el campo. Placeholder en `--color-text-muted`.

### Estados deshabilitados
- Tres canales: relleno, tinta (muted) y cursor `not-allowed`; nunca opacidad sola.

### Carga inicial
- Mientras llega el primer lote de datos (`ready=false`) no se muestran vacíos falsos: los mensajes «Nada registrado…» esperan a `ready`, y el total del header y las cifras del resumen muestran `—`. `main` lleva `aria-busy` hasta el primer lote. Sin skeleton con spinner (la API local responde casi instantáneo; el gate evita el flash mentiroso sin parpadear).

### Filas de resumen (recibo)
- Un bloque con borde hairline; cada fila: etiqueta a la izquierda, cifra a la derecha (`tabular-nums`), hairline entre filas.
- Fila "Total gastado" con la cifra grande (1.75rem); el resto de las cifras a 14px.

### Movimientos (búsqueda y orden)
- Toolbar sobre la lista (solo con gastos cargados): buscador instantáneo por nota/categoría/fecha y orden Fecha|Monto, ambos en cliente sobre el mes ya cargado (sin llamadas extra). Con búsqueda activa el título muestra el conteo `Movimientos (n)`.
- Sin coincidencias: mensaje con pista («Prueba con otra nota o categoría»), nunca un vacío mudo.
- `Copiar resumen del mes` (text-action bajo la comparación del header): copia al portapapeles total, gastos, débito, crédito y comparación vs mes anterior; toast de confirmación o de error si no hay portapapeles.

### Proyección y libre (Total)
- Fila «Libre en presupuestos» dentro del bloque de resumen, solo si hay presupuestos con monto > 0: suma de (presupuesto − gastado) sobre las categorías presupuestadas; puede ser negativa si hay excesos.
- Línea «Proyección al cierre» bajo la comparación del mes, solo en el mes en curso: ritmo diario (total ÷ días transcurridos) × días del mes + recurrentes pendientes de pago. En meses pasados se oculta (el cierre ya es el total real). La copia del resumen incluye la proyección cuando aplica.
- Con presupuestos vigentes y libre > 0, la línea suma «libre hoy $X/día» (libre ÷ días restantes incluyendo hoy): el monto diario seguro desde hoy al cierre.
- Presupuesto aún no excedido pero con proyección sobre el monto: la fila muestra «Proyectado: excede en $X» en acento (solo mes en curso); la barra sigue mostrando el gasto real, no el proyectado.

### Gráfico de anillo (donut)
- Anillo de 16px sobre canvas de 240px: una rebanada con acento, el resto en neutro `#566074`, separadas por un hueco angular; centro vacío (el total vive solo en el header).
- Leyenda: punto de color igual a la rebanada, categoría y método de pago; a la derecha, monto y porcentaje apilados.

### Gráfico de tendencia
- Línea plateada (`--color-text-secondary`) con área sutil bajo la curva, puntos neutros `#566074` y último mes en acento; etiquetas de eje/valores en mono muted. La línea (no barras) se eligió para leer la evolución de 6 meses como una sola serie temporal.

### Keycap (chip Débito/Crédito)
- Texto mono 11px, borde hairline, fondo surface, radio 6px.
- Crédito: borde acento, texto acento, fondo `--color-accent-soft`.

### Toast
- Card centrada abajo (safe-area), borde fuerte, sombra 6px/16px, texto 13px.
- Acción opcional "Deshacer": texto `--color-accent` peso 500, sin relleno ni borde.
- Duración: 2.4s sin acción, 6s con acción.

### Confirmaciones y renombrar (diálogos en la app)
- Nada de `confirm()`/`prompt()`/`alert()` del navegador: toda confirmación ocurre en `#confirmDialog` (mensaje + Cancelar ghost / acción primaria roja, foco inicial en Cancelar) y el renombre en `#renameDialog` (campo con error inline, foco y selección al abrir). Ambos con `<dialog>` nativo estilado como el resto de modales (Esc y backdrop nativos).

## Espaciado (4px grid)

- Dentro de controles: 4 a 12px.
- Entre filas de una lista: 8px.
- Entre grupos: 16 a 24px.
- Entre secciones: 32 a 64px.
- Altura de filas: 36px (compacto) o 44px (touch, mínimo en todo control táctil: tabs, text-actions, acción del toast).
- Contenedor máximo: 720px, centrado, márgenes 16px.

## Layout

- Dropdown de mes en el header a la izquierda, total del mes (número grande) a la derecha.
- Cuatro pestañas: Desglose, Agregar, Recurrentes, Total.
- Todo móvil primero (iPhone), proporcional en desktop.
- Safe area respetada: `viewport-fit=cover`, `black-translucent`, padding superior con `env(safe-area-inset-top)` y toast con `env(safe-area-inset-bottom)`.

## Cómo mantener

1. Cualquier color nuevo debe ir en `:root` como token. Nunca colores sueltos en reglas sueltas.
2. Nunca agregar un segundo acento visible (`#e5484d` distinto al token `--color-accent`). Los gradientes y shaders WebGL que no introduzcan un color de acento adicional sobre el token `--color-accent` están permitidos. Los colores semánticos (éxito, error) usarse para significado y no para decoración, respetando la rampa de tonos oscuros.
3. Mantener los pesos de fuente en 400/500. No subir a 700+.
4. Los montos en CLP siempre con `fmtCLPNumber` (puntos de miles, sin decimales).
5. Antes de cambiar algo visual, revisar este archivo y actualizarlo si la decisión cambia.

## Archivos relacionados

- `static/style.css` — implementación de tokens y componentes (se importa desde `src/main.jsx`).
- `src/App.jsx` — toda la UI en React (formateo de montos, navegación de meses, gráficos canvas).
- `app.py` — backend (sin cambios visuales).

## Build

El frontend es React + Vite: `npm run build` vierte `static/index.html` + `static/assets/*`
(los assets construidos se commitean; Flask los sirve tal cual). Tras tocar `src/*` o
`static/style.css`, correr el build antes de probar o commitear.
