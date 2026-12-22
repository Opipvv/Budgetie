# Gastos CLP

Tracker personal de gastos en pesos chilenos (CLP, enteros, por mes). Hecho para usarse desde el iPhone.

## Correr local

```bat
Gastos CLP.bat
```

O manual:

```bash
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
npm install          # solo la primera vez (React + Vite)
npm run build        # compila el frontend a static/
python app.py
```

Abrir http://localhost:5000 (o la URL de red local que muestra el .bat).

Para desarrollar con recarga automática: `npm run dev` (puerto 5173, proxieda `/api`
a Flask corriendo en :5000). Después de cambiar `src/*` o `static/style.css`, correr
`npm run build` para que Flask sirva los cambios.

## Usar desde el iPhone

- Misma WiFi: abrir `http://<IP-del-PC>:5000` (el .bat la muestra).
- URL p?blica (recomendado): ejecutar `run-tunnel.bat` (requiere cloudflared o ngrok) y abrir la URL https que entrega.
- Deploy: Render/Railway usando `render.yaml` / `Procfile` (configurar disco persistente para `expenses.db`).

En Safari: Compartir -> Agregar a pantalla de inicio.

## Seguridad (opcional)

Para exponerlo por URL p?blica, define un PIN:

```bat
set APP_PIN=1234
python app.py
```

## Respaldo

Desde la pesta?a Total puedes descargar/restaurar un respaldo JSON. El Excel exporta pero no re-importa.

## Stack

- Python + Flask + SQLite (`expenses.db`)
- HTML/CSS/JS vanilla (sin build)
