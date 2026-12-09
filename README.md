# Gastos CLP

Tracker mínimo de gastos en pesos chilenos, pensado para abrir desde el iPhone
por una URL propia. Todo en CLP, enteros, agrupados por mes.

## Corrido local

```bash
python -m venv .venv
.venv\Scripts\activate      # Windows
# o source .venv/bin/activate  # Mac/Linux

pip install -r requirements.txt
python app.py
```

Abrir http://localhost:5000

## Despliegue (URL propia)

Subir este repo a GitHub y conectar a Render o Railway. Te dan una URL tipo
`https://tu-app.onrender.com` que abres en Safari. En el iPhone, usa
“Compartir → Añadir a pantalla de inicio” para usarla como app.

La base de datos es un archivo `expenses.db` en el disco (SQLite).

## Stack

- Python + Flask (backend)
- SQLite (almacenamiento, un archivo)
- Vanilla HTML/CSS/JS (frontend, sin build)
- Diseño siguiendo tokens Hallmark (modo claro/oscuro, móvil primero)
"# Budgetie" 
