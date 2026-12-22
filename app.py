import io
import os
import sqlite3
import threading
from contextlib import closing, contextmanager
from datetime import datetime
import hashlib
from flask import Flask, request, jsonify, send_from_directory, send_file, redirect, make_response
from openpyxl import Workbook
from openpyxl.chart import PieChart, Reference
from openpyxl.chart.label import DataLabelList
from openpyxl.chart.series import DataPoint
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter

app = Flask(__name__, static_folder="static", static_url_path="")

DB_PATH = os.path.join(os.path.dirname(__file__), "expenses.db")
APP_PIN = os.environ.get("APP_PIN", "")
APP_SECRET = os.environ.get("APP_SECRET") or (hashlib.sha256(("gastos-clp:" + APP_PIN).encode()).hexdigest() if APP_PIN else "dev")

def _pin_ok():
    return (not APP_PIN) or request.cookies.get("gastos_pin") == APP_SECRET

LOGIN_HTML = '''<!DOCTYPE html><html lang="es"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1,viewport-fit=cover">
<meta name="theme-color" content="#0b0d14"><title>Gastos CLP</title>
<style>
body{margin:0;min-height:100vh;display:grid;place-items:center;background:#0b0d14;color:#eef0f5;font:16px system-ui,-apple-system,sans-serif;padding:24px}
form{width:min(320px,100%);display:flex;flex-direction:column;gap:12px}
h1{margin:0 0 4px;font-size:20px;font-weight:500}p{margin:0 0 8px;color:#a3a9b8;font-size:14px}
input{background:#1a1e26;border:1px solid rgba(238,240,245,.14);color:#eef0f5;border-radius:10px;padding:12px 16px;font:16px inherit}
button{background:#e5484d;color:#0b0d14;border:0;border-radius:10px;padding:12px 16px;font:16px inherit;font-weight:500;cursor:pointer;min-height:44px}
.err{color:#e5484d;font-size:13px;min-height:1.2em}
</style></head><body><form method="post" action="/api/login">
<h1>Gastos CLP</h1><p>Ingresa tu PIN para continuar.</p>
<input type="password" name="pin" inputmode="numeric" autocomplete="current-password" placeholder="PIN" autofocus>
<div class="err">__ERR__</div>
<button type="submit">Entrar</button></form></body></html>'''
_db_init_lock = threading.Lock()
_initialized_db_path = None
DEFAULT_CATEGORIES = ("Comida", "Transporte", "Servicios", "Ocio", "Salud", "Otro")
VALID_PAYMENT_METHODS = {"debito", "credito"}
VALID_FREQUENCIES = {"Mensual", "Trimestral", "Anual"}


def get_db():
    conn = sqlite3.connect(DB_PATH, timeout=10)
    conn.row_factory = sqlite3.Row
    return conn


@contextmanager
def db_session():
    with closing(get_db()) as conn:
        with conn:
            yield conn


def init_db():
    global _initialized_db_path
    with db_session() as conn:
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS expenses (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                amount INTEGER NOT NULL,
                category TEXT NOT NULL,
                note TEXT,
                date TEXT NOT NULL,
                created_at TEXT NOT NULL,
                payment_method TEXT NOT NULL DEFAULT 'debito'
            )
            """
        )
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS categories (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT NOT NULL UNIQUE COLLATE NOCASE,
                created_at TEXT NOT NULL
            )
            """
        )
        conn.execute(
            "CREATE INDEX IF NOT EXISTS idx_expenses_date ON expenses(date)"
        )

        # Tabla de gastos recurrentes (definición)
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS recurring_expenses (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT NOT NULL,
                amount INTEGER NOT NULL,
                frequency TEXT NOT NULL DEFAULT 'Mensual',
                active INTEGER NOT NULL DEFAULT 1,
                created_at TEXT NOT NULL
            )
            """
        )
        conn.execute(
            "CREATE INDEX IF NOT EXISTS idx_recurring_active ON recurring_expenses(active)"
        )

        # Tabla de pagos de recurrentes por mes
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS recurring_payments (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                recurring_id INTEGER NOT NULL,
                month TEXT NOT NULL,
                paid INTEGER NOT NULL DEFAULT 1,
                paid_at TEXT NOT NULL,
                FOREIGN KEY (recurring_id) REFERENCES recurring_expenses(id)
            )
            """
        )
        conn.execute(
            "CREATE UNIQUE INDEX IF NOT EXISTS idx_recurring_payment_unique "
            "ON recurring_payments(recurring_id, month)"
        )

        # Presupuesto mensual por categoria
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS budgets (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                category TEXT NOT NULL,
                month TEXT NOT NULL,
                amount INTEGER NOT NULL,
                created_at TEXT NOT NULL
            )
            """
        )
        conn.execute(
            "CREATE UNIQUE INDEX IF NOT EXISTS idx_budgets_unique "
            "ON budgets(category, month)"
        )

        # Migraciones para bases creadas antes de estas funciones.
        cols = [r["name"] for r in conn.execute("PRAGMA table_info(expenses)").fetchall()]
        if "payment_method" not in cols:
            conn.execute(
                "ALTER TABLE expenses ADD COLUMN payment_method TEXT NOT NULL DEFAULT 'debito'"
            )
        recurring_cols = [r["name"] for r in conn.execute("PRAGMA table_info(recurring_expenses)").fetchall()]
        if "category" not in recurring_cols:
            conn.execute("ALTER TABLE recurring_expenses ADD COLUMN category TEXT NOT NULL DEFAULT 'Recurrente'")
        if "payment_method" not in recurring_cols:
            conn.execute("ALTER TABLE recurring_expenses ADD COLUMN payment_method TEXT NOT NULL DEFAULT 'debito'")
        payment_cols = [r["name"] for r in conn.execute("PRAGMA table_info(recurring_payments)").fetchall()]
        if "expense_id" not in payment_cols:
            conn.execute("ALTER TABLE recurring_payments ADD COLUMN expense_id INTEGER")

        now = datetime.now().isoformat()
        names = set(DEFAULT_CATEGORIES)
        names.update(r["category"] for r in conn.execute("SELECT DISTINCT category FROM expenses") if r["category"])
        names.update(r["category"] for r in conn.execute("SELECT DISTINCT category FROM recurring_expenses") if r["category"])
        for name in names:
            conn.execute("INSERT OR IGNORE INTO categories (name, created_at) VALUES (?, ?)", (name, now))
    _initialized_db_path = DB_PATH


def ensure_db():
    if _initialized_db_path != DB_PATH or not os.path.exists(DB_PATH):
        with _db_init_lock:
            if _initialized_db_path != DB_PATH or not os.path.exists(DB_PATH):
                init_db()


@app.before_request
def _init():
    if request.method == "OPTIONS":
        return "", 200
    if APP_PIN:
        public = request.path in ("/login", "/api/login")
        is_static = request.path.endswith((".css", ".js", ".svg", ".webmanifest", ".png", ".ico", ".webp"))
        if not public and not is_static and not _pin_ok():
            if request.path.startswith("/api"):
                return jsonify({"error": "no autorizado"}), 401
            return redirect("/login")
    if request.path.startswith("/api") or request.path in ("/", "/login"):
        ensure_db()


@app.after_request
def _add_cors_headers(response):
    response.headers["Access-Control-Allow-Origin"] = "*"
    response.headers["Access-Control-Allow-Methods"] = "GET, POST, PUT, DELETE, OPTIONS"
    response.headers["Access-Control-Allow-Headers"] = "Content-Type, Authorization"
    response.headers["Access-Control-Expose-Headers"] = "Content-Disposition"
    return response


@app.route("/")
def index():
    return send_from_directory("static", "index.html")


@app.route("/login", methods=["GET"])
def login_page():
    err = "PIN incorrecto" if request.args.get("e") else ""
    return LOGIN_HTML.replace("__ERR__", err)


@app.route("/api/login", methods=["POST", "OPTIONS"], strict_slashes=False)
def login_api():
    if not APP_PIN:
        return jsonify({"ok": True})
    pin = (request.form.get("pin") or (request.get_json(silent=True) or {}).get("pin") or "").strip()
    if pin != APP_PIN:
        if request.is_json:
            return jsonify({"error": "PIN incorrecto"}), 401
        return redirect("/login?e=1")
    resp = make_response(redirect("/"))
    resp.set_cookie("gastos_pin", APP_SECRET, httponly=True, samesite="Lax", max_age=60 * 60 * 24 * 365)
    return resp


@app.route("/api/logout", methods=["POST", "OPTIONS"], strict_slashes=False)
def logout_api():
    resp = make_response("", 204)
    resp.delete_cookie("gastos_pin")
    return resp


def _validate_expense_data(data):
    try:
        amount = int(data.get("amount", 0))
    except (TypeError, ValueError):
        return None, (jsonify({"error": "monto invalido"}), 400)
    if amount <= 0:
        return None, (jsonify({"error": "monto debe ser mayor a 0"}), 400)
    category = (data.get("category") or "Otro").strip()
    if not category:
        return None, (jsonify({"error": "categoria requerida"}), 400)
    date = data.get("date")
    try:
        datetime.strptime(date, "%Y-%m-%d")
    except (TypeError, ValueError):
        return None, (jsonify({"error": "fecha invalida"}), 400)
    payment_method = data.get("payment_method", "debito")
    if payment_method not in VALID_PAYMENT_METHODS:
        return None, (jsonify({"error": "metodo de pago invalido"}), 400)
    return {"amount": amount, "category": category, "note": (data.get("note") or "").strip(), "date": date, "payment_method": payment_method}, None


@app.route("/api/expenses", methods=["GET", "POST", "OPTIONS"], strict_slashes=False)
def expenses():
    if request.method == "GET":
        month = request.args.get("month")  # YYYY-MM
        if not month:
            month = datetime.now().strftime("%Y-%m")
        prefix = f"{month}-"
        with db_session() as conn:
            rows = conn.execute(
                "SELECT * FROM expenses WHERE date LIKE ? ORDER BY date DESC, id DESC",
                (prefix + "%",),
            ).fetchall()
        return jsonify([dict(r) for r in rows])

    # POST
    data = request.get_json(force=True, silent=True) or {}
    values, error = _validate_expense_data(data)
    if error:
        return error
    created_at = datetime.now().isoformat()
    with db_session() as conn:
        cur = conn.execute(
            "INSERT INTO expenses (amount, category, note, date, created_at, payment_method) "
            "VALUES (?, ?, ?, ?, ?, ?)",
            (values["amount"], values["category"], values["note"], values["date"], created_at, values["payment_method"]),
        )
        new_id = cur.lastrowid
        row = conn.execute("SELECT * FROM expenses WHERE id = ?", (new_id,)).fetchone()
    return jsonify(dict(row)), 201


@app.route("/api/expenses/<int:expense_id>", methods=["PUT", "DELETE", "OPTIONS"], strict_slashes=False)
def expense_detail(expense_id):
    if request.method == "PUT":
        values, error = _validate_expense_data(request.get_json(force=True, silent=True) or {})
        if error:
            return error
        with db_session() as conn:
            cur = conn.execute(
                "UPDATE expenses SET amount=?, category=?, note=?, date=?, payment_method=? WHERE id=?",
                (values["amount"], values["category"], values["note"], values["date"], values["payment_method"], expense_id),
            )
            if cur.rowcount == 0:
                return jsonify({"error": "no encontrado"}), 404
            row = conn.execute("SELECT * FROM expenses WHERE id=?", (expense_id,)).fetchone()
        return jsonify(dict(row))
    with db_session() as conn:
        cur = conn.execute("DELETE FROM expenses WHERE id = ?", (expense_id,))
        if cur.rowcount == 0:
            return jsonify({"error": "no encontrado"}), 404
    return "", 204


def _resolve_export_range(period, month_str):
    """Devuelve (start_date, end_date, label) calendario para mensual, trimestral o anual."""
    if period not in {"mensual", "trimestral", "anual", "todo"}:
        raise ValueError("periodo invalido")
    if period == "todo":
        return "0000-01-01", "9999-12-31", "historial"
    try:
        dt = datetime.strptime(month_str, "%Y-%m")
    except (TypeError, ValueError):
        raise ValueError("mes invalido")

    year, month = dt.year, dt.month
    if period == "mensual":
        return f"{year:04d}-{month:02d}-01", f"{year:04d}-{month:02d}-31", f"{year:04d}-{month:02d}"
    if period == "trimestral":
        quarter = (month - 1) // 3 + 1
        start_m = (quarter - 1) * 3 + 1
        end_m = start_m + 2
        return (
            f"{year:04d}-{start_m:02d}-01",
            f"{year:04d}-{end_m:02d}-31",
            f"{year:04d}-Q{quarter}",
        )
    return f"{year:04d}-01-01", f"{year:04d}-12-31", f"{year:04d}"


_EXPORT_HEADER_FILL = PatternFill(fill_type="solid", fgColor="11141C")
_EXPORT_HEADER_FONT = Font(name="Calibri", size=11, bold=True, color="EEF0F5")
_EXPORT_BODY_FONT = Font(name="Calibri", size=11, color="11141C")
_EXPORT_TOTAL_FONT = Font(name="Calibri", size=11, bold=True, color="11141C")
_EXPORT_TOTAL_FILL = PatternFill(fill_type="solid", fgColor="F4F5F7")
_EXPORT_THIN_SIDE = Side(style="thin", color="D8DCE3")
_EXPORT_ACCENT_SIDE = Side(style="medium", color="E5484D")
_EXPORT_ROW_BORDER = Border(bottom=_EXPORT_THIN_SIDE)
_EXPORT_HEADER_BORDER = Border(bottom=_EXPORT_ACCENT_SIDE)
_EXPORT_TOTAL_BORDER = Border(top=_EXPORT_THIN_SIDE, bottom=_EXPORT_THIN_SIDE)
_CHART_COLORS = ["E5484D", "2F3545", "4B5563", "6B7280", "9CA3AF", "CBD5E1"]


def _write_export_table(
    ws,
    start_row,
    headers,
    rows,
    currency_cols=(),
    pct_cols=(),
    subtotal_cols=(),
    with_filter=False,
    with_total=True,
):
    """Escribe una tabla formateada en `ws` desde `start_row` y devuelve (first_data_row, last_data_row, end_row)."""
    ws.row_dimensions[start_row].height = 24
    for col_idx, header in enumerate(headers, start=1):
        cell = ws.cell(row=start_row, column=col_idx, value=header)
        cell.fill = _EXPORT_HEADER_FILL
        cell.font = _EXPORT_HEADER_FONT
        cell.border = _EXPORT_HEADER_BORDER
        is_num = col_idx in currency_cols or col_idx in pct_cols
        cell.alignment = Alignment(horizontal="right" if is_num else "left", vertical="center")

    first_data_row = start_row + 1
    for offset, row_vals in enumerate(rows):
        r_idx = first_data_row + offset
        ws.row_dimensions[r_idx].height = 20
        for col_idx, val in enumerate(row_vals, start=1):
            cell = ws.cell(row=r_idx, column=col_idx, value=val)
            cell.font = _EXPORT_BODY_FONT
            cell.border = _EXPORT_ROW_BORDER
            if col_idx in currency_cols:
                cell.number_format = "$#,##0"
                cell.alignment = Alignment(horizontal="right", vertical="center")
            elif col_idx in pct_cols:
                cell.number_format = "0.0%"
                cell.alignment = Alignment(horizontal="right", vertical="center")
            else:
                cell.alignment = Alignment(horizontal="left", vertical="center")

    last_data_row = max(start_row + len(rows), start_row)
    last_col = get_column_letter(len(headers))
    if with_filter:
        ws.auto_filter.ref = f"A{start_row}:{last_col}{last_data_row}"

    end_row = last_data_row
    if with_total:
        total_row = last_data_row + 1
        ws.row_dimensions[total_row].height = 22
        ws.cell(row=total_row, column=1, value="Total")
        for col_idx in range(1, len(headers) + 1):
            cell = ws.cell(row=total_row, column=col_idx)
            cell.font = _EXPORT_TOTAL_FONT
            cell.fill = _EXPORT_TOTAL_FILL
            cell.border = _EXPORT_TOTAL_BORDER
            if col_idx in subtotal_cols:
                col_letter = get_column_letter(col_idx)
                cell.value = (
                    f"=SUBTOTAL(9,{col_letter}{first_data_row}:{col_letter}{last_data_row})"
                    if rows
                    else 0
                )
                if col_idx in currency_cols:
                    cell.number_format = "$#,##0"
                cell.alignment = Alignment(horizontal="right", vertical="center")
            elif col_idx in pct_cols:
                col_letter = get_column_letter(col_idx)
                cell.value = (
                    f"=SUBTOTAL(9,{col_letter}{first_data_row}:{col_letter}{last_data_row})"
                    if rows
                    else 0
                )
                cell.number_format = "0.0%"
                cell.alignment = Alignment(horizontal="right", vertical="center")
            else:
                cell.alignment = Alignment(horizontal="left", vertical="center")
        end_row = total_row

    for col_idx, header in enumerate(headers, start=1):
        max_len = len(str(header))
        for row_vals in rows:
            val = row_vals[col_idx - 1]
            text = (
                f"${val:,.0f}"
                if col_idx in currency_cols and isinstance(val, (int, float))
                else str(val or "")
            )
            max_len = max(max_len, len(text))
        col_letter = get_column_letter(col_idx)
        desired = min(max(max_len + 5, 12), 42)
        current = ws.column_dimensions[col_letter].width or 0
        if desired > current:
            ws.column_dimensions[col_letter].width = desired

    return first_data_row, last_data_row, end_row


def _add_pie_chart(ws, title, header_row, first_data_row, last_data_row, anchor):
    """Agrega un gráfico de torta nativo de Excel apuntando a etiquetas (col A) y montos (col B)."""
    chart = PieChart()
    chart.title = title
    chart.width = 14
    chart.height = 9
    chart.legend.position = "b"

    data = Reference(ws, min_col=2, min_row=header_row, max_row=last_data_row)
    cats = Reference(ws, min_col=1, min_row=first_data_row, max_row=last_data_row)
    chart.add_data(data, titles_from_data=True)
    chart.set_categories(cats)

    labels = DataLabelList()
    labels.showPercent = True
    labels.showCatName = False
    labels.showVal = False
    labels.showSerName = False
    labels.showLeaderLines = True
    chart.dataLabels = labels

    series = chart.series[0]
    count = last_data_row - first_data_row + 1
    for idx in range(count):
        pt = DataPoint(idx=idx)
        pt.graphicalProperties.solidFill = _CHART_COLORS[idx % len(_CHART_COLORS)]
        series.dPt.append(pt)

    ws.add_chart(chart, anchor)


def _aggregate_summary(summary_rows, grand_total, key_fn):
    totals = {}
    for r in summary_rows:
        label = key_fn(r)
        totals[label] = totals.get(label, 0) + r["total"]
    ordered = sorted(totals.items(), key=lambda kv: kv[1], reverse=True)
    return [
        [label, total, (total / grand_total) if grand_total > 0 else 0]
        for label, total in ordered
    ]


def _build_export_workbook(expense_rows, summary_rows, grand_total):
    wb = Workbook()
    ws_mov = wb.active
    ws_mov.title = "Movimientos"
    ws_mov.freeze_panes = "A2"

    mov_data = [
        [
            r["date"],
            r["category"],
            "Crédito" if r["payment_method"] == "credito" else "Débito",
            r["note"] or "",
            r["amount"],
        ]
        for r in expense_rows
    ]
    _write_export_table(
        ws_mov,
        1,
        ["Fecha", "Categoría", "Pago con", "Nota", "Monto (CLP)"],
        mov_data,
        currency_cols={5},
        subtotal_cols={5},
        with_filter=True,
    )

    ws_sum = wb.create_sheet("Resumen")
    ws_sum.freeze_panes = "A2"
    sum_data = [
        [
            r["category"],
            "Crédito" if r["payment_method"] == "credito" else "Débito",
            r["n"],
            r["total"],
            (r["total"] / grand_total) if grand_total > 0 else 0,
        ]
        for r in summary_rows
    ]
    _, _, main_end = _write_export_table(
        ws_sum,
        1,
        ["Categoría", "Pago con", "Cantidad", "Total (CLP)", "% del período"],
        sum_data,
        currency_cols={4},
        pct_cols={5},
        subtotal_cols={3, 4},
        with_filter=True,
    )

    if summary_rows:
        cat_rows = _aggregate_summary(summary_rows, grand_total, lambda r: r["category"])
        cat_header_row = main_end + 2
        c_first, c_last, c_end = _write_export_table(
            ws_sum,
            cat_header_row,
            ["Por categoría", "Total (CLP)", "%"],
            cat_rows,
            currency_cols={2},
            pct_cols={3},
            with_total=False,
        )
        _add_pie_chart(ws_sum, "Gastos por categoría", cat_header_row, c_first, c_last, "G2")

        pm_rows = _aggregate_summary(
            summary_rows,
            grand_total,
            lambda r: "Crédito" if r["payment_method"] == "credito" else "Débito",
        )
        pm_header_row = c_end + 2
        p_first, p_last, _ = _write_export_table(
            ws_sum,
            pm_header_row,
            ["Por método de pago", "Total (CLP)", "%"],
            pm_rows,
            currency_cols={2},
            pct_cols={3},
            with_total=False,
        )
        _add_pie_chart(ws_sum, "Débito vs Crédito", pm_header_row, p_first, p_last, "G19")

    return wb


@app.route("/api/export", methods=["GET", "OPTIONS"], strict_slashes=False)
def export_expenses():
    period = (request.args.get("period") or "mensual").strip().lower()
    month_str = request.args.get("month") or datetime.now().strftime("%Y-%m")
    try:
        start_date, end_date, label = _resolve_export_range(period, month_str)
    except ValueError as exc:
        return jsonify({"error": str(exc)}), 400

    with db_session() as conn:
        expense_rows = conn.execute(
            "SELECT date, category, payment_method, note, amount "
            "FROM expenses WHERE date >= ? AND date <= ? ORDER BY date DESC, id DESC",
            (start_date, end_date),
        ).fetchall()
        summary_rows = conn.execute(
            "SELECT category, payment_method, COUNT(*) as n, SUM(amount) as total "
            "FROM expenses WHERE date >= ? AND date <= ? "
            "GROUP BY category, payment_method ORDER BY total DESC",
            (start_date, end_date),
        ).fetchall()
        total_row = conn.execute(
            "SELECT SUM(amount) as total FROM expenses WHERE date >= ? AND date <= ?",
            (start_date, end_date),
        ).fetchone()

    grand_total = total_row["total"] or 0
    wb = _build_export_workbook(expense_rows, summary_rows, grand_total)
    buf = io.BytesIO()
    wb.save(buf)
    buf.seek(0)
    return send_file(
        buf,
        mimetype="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        as_attachment=True,
        download_name=f"gastos-{label}.xlsx",
    )


@app.route("/api/summary", methods=["GET", "OPTIONS"], strict_slashes=False)
def summary():
    month = request.args.get("month") or datetime.now().strftime("%Y-%m")
    try:
        current = datetime.strptime(month, "%Y-%m")
    except ValueError:
        return jsonify({"error": "mes invalido"}), 400
    prefix = f"{month}-"
    previous_month = f"{current.year - 1:04d}-12" if current.month == 1 else f"{current.year:04d}-{current.month - 1:02d}"
    with db_session() as conn:
        rows = conn.execute(
            "SELECT category, payment_method, SUM(amount) as total, COUNT(*) as n "
            "FROM expenses WHERE date LIKE ? GROUP BY category, payment_method "
            "ORDER BY total DESC",
            (prefix + "%",),
        ).fetchall()
        total_row = conn.execute(
            "SELECT SUM(amount) as total FROM expenses WHERE date LIKE ?",
            (prefix + "%",),
        ).fetchone()
        payment_rows = conn.execute(
            "SELECT payment_method, SUM(amount) AS total FROM expenses WHERE date LIKE ? GROUP BY payment_method",
            (prefix + "%",),
        ).fetchall()
        previous_total = conn.execute(
            "SELECT SUM(amount) AS total FROM expenses WHERE date LIKE ?", (previous_month + "-%",)
        ).fetchone()["total"] or 0
    categories = [dict(r) for r in rows]
    grand_total = total_row["total"] or 0
    by_payment_method = {"debito": 0, "credito": 0}
    by_payment_method.update({r["payment_method"]: r["total"] for r in payment_rows})
    diff = grand_total - previous_total
    pct = (diff / previous_total) if previous_total else None
    return jsonify({"month": month, "total": grand_total, "categories": categories,
                    "by_payment_method": by_payment_method,
                    "prev_month": {"month": previous_month, "total": previous_total, "diff": diff, "pct": pct}})


@app.route("/api/categories", methods=["GET", "POST", "OPTIONS"], strict_slashes=False)
def categories():
    if request.method == "GET":
        with db_session() as conn:
            rows = conn.execute("SELECT * FROM categories ORDER BY name COLLATE NOCASE").fetchall()
        return jsonify([dict(r) for r in rows])
    name = (request.get_json(force=True, silent=True) or {}).get("name", "").strip()
    if not name:
        return jsonify({"error": "nombre requerido"}), 400
    try:
        with db_session() as conn:
            cur = conn.execute("INSERT INTO categories (name, created_at) VALUES (?, ?)", (name, datetime.now().isoformat()))
            row = conn.execute("SELECT * FROM categories WHERE id=?", (cur.lastrowid,)).fetchone()
        return jsonify(dict(row)), 201
    except sqlite3.IntegrityError:
        return jsonify({"error": "la categoria ya existe"}), 409


@app.route("/api/categories/<int:category_id>", methods=["PUT", "DELETE", "OPTIONS"], strict_slashes=False)
def category_detail(category_id):
    with db_session() as conn:
        row = conn.execute("SELECT * FROM categories WHERE id=?", (category_id,)).fetchone()
        if not row:
            return jsonify({"error": "no encontrado"}), 404
        if request.method == "PUT":
            name = (request.get_json(force=True, silent=True) or {}).get("name", "").strip()
            if not name:
                return jsonify({"error": "nombre requerido"}), 400
            try:
                conn.execute("UPDATE categories SET name=? WHERE id=?", (name, category_id))
                conn.execute("UPDATE expenses SET category=? WHERE category=?", (name, row["name"]))
                conn.execute("UPDATE recurring_expenses SET category=? WHERE category=?", (name, row["name"]))
                conn.execute("UPDATE budgets SET category=? WHERE category=?", (name, row["name"]))
            except sqlite3.IntegrityError:
                return jsonify({"error": "la categoria ya existe"}), 409
            return jsonify(dict(conn.execute("SELECT * FROM categories WHERE id=?", (category_id,)).fetchone()))
        count = conn.execute("SELECT COUNT(*) AS n FROM categories").fetchone()["n"]
        in_use = conn.execute("SELECT 1 FROM expenses WHERE category=? UNION SELECT 1 FROM recurring_expenses WHERE category=?", (row["name"], row["name"])).fetchone()
        if count <= 1 or in_use:
            return jsonify({"error": "no se puede eliminar una categoria en uso o la ultima categoria"}), 409
        conn.execute("DELETE FROM budgets WHERE category=?", (row["name"],))
        conn.execute("DELETE FROM categories WHERE id=?", (category_id,))
    return "", 204


# --- Presupuesto mensual por categoria ---

def _parse_month(month):
    try:
        datetime.strptime(month, "%Y-%m")
    except (TypeError, ValueError):
        return None
    return month


@app.route("/api/budgets", methods=["GET", "PUT", "OPTIONS"], strict_slashes=False)
def budgets():
    if request.method == "GET":
        month = _parse_month(request.args.get("month") or datetime.now().strftime("%Y-%m"))
        if not month:
            return jsonify({"error": "mes invalido"}), 400
        with db_session() as conn:
            rows = conn.execute(
                "SELECT category, amount FROM budgets WHERE month=? ORDER BY category COLLATE NOCASE",
                (month,),
            ).fetchall()
            if not rows:
                # Sin presupuestos en este mes: arrastrar los del mes anterior más reciente
                prev = conn.execute("SELECT MAX(month) AS m FROM budgets WHERE month < ?", (month,)).fetchone()
                if prev and prev["m"]:
                    rows = conn.execute(
                        "SELECT category, amount FROM budgets WHERE month=? ORDER BY category COLLATE NOCASE",
                        (prev["m"],),
                    ).fetchall()
            spent_rows = conn.execute(
                "SELECT category, SUM(amount) AS total FROM expenses WHERE date LIKE ? GROUP BY category",
                (month + "-%",),
            ).fetchall()
        spent = {r["category"]: r["total"] for r in spent_rows}
        items = []
        for r in rows:
            used = spent.get(r["category"], 0)
            amount = r["amount"]
            items.append({
                "category": r["category"],
                "amount": amount,
                "spent": used,
                "remaining": amount - used,
                "pct": (used / amount) if amount else 0,
            })
        return jsonify({"month": month, "items": items})

    data = request.get_json(force=True, silent=True) or {}
    month = _parse_month(data.get("month") or datetime.now().strftime("%Y-%m"))
    if not month:
        return jsonify({"error": "mes invalido"}), 400
    items = data.get("items")
    if not isinstance(items, list):
        return jsonify({"error": "items requerido"}), 400
    parsed = []
    for item in items:
        category = (item.get("category") or "").strip()
        if not category:
            return jsonify({"error": "categoria requerida"}), 400
        try:
            amount = int(item.get("amount") or 0)
        except (TypeError, ValueError):
            return jsonify({"error": "monto invalido"}), 400
        if amount < 0:
            return jsonify({"error": "monto debe ser mayor o igual a 0"}), 400
        parsed.append((category, amount))
    now = datetime.now().isoformat()
    with db_session() as conn:
        for category, amount in parsed:
            if amount == 0:
                conn.execute("DELETE FROM budgets WHERE category=? AND month=?", (category, month))
            else:
                conn.execute(
                    "INSERT INTO budgets (category, month, amount, created_at) VALUES (?, ?, ?, ?) "
                    "ON CONFLICT(category, month) DO UPDATE SET amount=excluded.amount",
                    (category, month, amount, now),
                )
    return jsonify({"month": month, "saved": len(parsed)})


@app.route("/api/months", methods=["GET", "OPTIONS"], strict_slashes=False)
def months_with_data():
    """Meses que ya tienen gastos o presupuestos, para que el selector nunca pierda datos."""
    with db_session() as conn:
        rows = conn.execute(
            "SELECT DISTINCT substr(date, 1, 7) AS m FROM expenses "
            "UNION SELECT DISTINCT month FROM budgets"
        ).fetchall()
    return jsonify({"months": sorted(r["m"] for r in rows if r["m"])})


@app.route("/api/backup", methods=["GET", "OPTIONS"], strict_slashes=False)
def backup_export():
    with db_session() as conn:
        data = {}
        for table in ("categories", "expenses", "recurring_expenses", "recurring_payments", "budgets"):
            rows = conn.execute(f"SELECT * FROM {table}").fetchall()
            data[table] = [dict(r) for r in rows]
    data["exported_at"] = datetime.now().isoformat()
    return jsonify(data)


@app.route("/api/backup/restore", methods=["POST", "OPTIONS"], strict_slashes=False)
def backup_restore():
    payload = request.get_json(force=True, silent=True) or {}
    required = {"categories", "expenses", "recurring_expenses", "recurring_payments", "budgets"}
    if not required.issubset(payload.keys()):
        return jsonify({"error": "respaldo invalido"}), 400
    with db_session() as conn:
        conn.execute("DELETE FROM recurring_payments")
        conn.execute("DELETE FROM recurring_expenses")
        conn.execute("DELETE FROM budgets")
        conn.execute("DELETE FROM expenses")
        conn.execute("DELETE FROM categories")
        for r in payload.get("categories", []):
            conn.execute("INSERT INTO categories (id,name,created_at) VALUES (?,?,?)", (r.get("id"), r["name"], r.get("created_at", datetime.now().isoformat())))
        for r in payload.get("expenses", []):
            conn.execute("INSERT INTO expenses (id,amount,category,note,date,created_at,payment_method) VALUES (?,?,?,?,?,?,?)",
                         (r.get("id"), r["amount"], r["category"], r.get("note",""), r["date"], r.get("created_at", datetime.now().isoformat()), r.get("payment_method","debito")))
        for r in payload.get("recurring_expenses", []):
            conn.execute("INSERT INTO recurring_expenses (id,name,amount,frequency,active,created_at,category,payment_method) VALUES (?,?,?,?,?,?,?,?)",
                         (r.get("id"), r["name"], r["amount"], r.get("frequency","Mensual"), r.get("active",1), r.get("created_at", datetime.now().isoformat()), r.get("category","Recurrente"), r.get("payment_method","debito")))
        for r in payload.get("recurring_payments", []):
            conn.execute("INSERT INTO recurring_payments (id,recurring_id,month,paid,paid_at,expense_id) VALUES (?,?,?,?,?,?)",
                         (r.get("id"), r["recurring_id"], r["month"], r.get("paid",1), r.get("paid_at", datetime.now().isoformat()), r.get("expense_id")))
        for r in payload.get("budgets", []):
            conn.execute("INSERT INTO budgets (id,category,month,amount,created_at) VALUES (?,?,?,?,?)",
                         (r.get("id"), r["category"], r["month"], r["amount"], r.get("created_at", datetime.now().isoformat())))
    return jsonify({"ok": True})


@app.route("/api/trend", methods=["GET", "OPTIONS"], strict_slashes=False)
def trend():
    month = _parse_month(request.args.get("month") or datetime.now().strftime("%Y-%m"))
    if not month:
        return jsonify({"error": "mes invalido"}), 400
    try:
        count = int(request.args.get("months", 6))
    except (TypeError, ValueError):
        return jsonify({"error": "cantidad de meses invalida"}), 400
    count = max(1, min(count, 24))

    dt = datetime.strptime(month, "%Y-%m")
    keys = []
    for offset in range(count - 1, -1, -1):
        m = dt.month - offset
        y = dt.year
        while m <= 0:
            m += 12
            y -= 1
        keys.append(f"{y:04d}-{m:02d}")

    with db_session() as conn:
        rows = conn.execute(
            "SELECT substr(date, 1, 7) AS month, SUM(amount) AS total FROM expenses "
            "WHERE date >= ? AND date <= ? GROUP BY month",
            (keys[0] + "-01", keys[-1] + "-31"),
        ).fetchall()
    totals = {r["month"]: r["total"] for r in rows}
    months = [{"month": k, "total": totals.get(k, 0)} for k in keys]
    return jsonify({"months": months, "max": max([m["total"] for m in months] or [0])})


# --- Gastos recurrentes ---

def _period_bounds(month, frequency):
    dt = datetime.strptime(month, "%Y-%m")
    if frequency == "Mensual":
        return month, month
    if frequency == "Trimestral":
        first = ((dt.month - 1) // 3) * 3 + 1
        return f"{dt.year:04d}-{first:02d}", f"{dt.year:04d}-{first + 2:02d}"
    return f"{dt.year:04d}-01", f"{dt.year:04d}-12"


def _validate_recurring_data(data):
    name = (data.get("name") or "").strip()
    if not name:
        return None, (jsonify({"error": "nombre requerido"}), 400)
    try:
        amount = int(data.get("amount", 0))
    except (TypeError, ValueError):
        return None, (jsonify({"error": "monto invalido"}), 400)
    if amount <= 0:
        return None, (jsonify({"error": "monto debe ser mayor a 0"}), 400)
    frequency = (data.get("frequency") or "Mensual").strip()
    if frequency not in VALID_FREQUENCIES:
        return None, (jsonify({"error": "frecuencia invalida"}), 400)
    category = (data.get("category") or "Recurrente").strip()
    if not category:
        return None, (jsonify({"error": "categoria requerida"}), 400)
    payment_method = data.get("payment_method", "debito")
    if payment_method not in VALID_PAYMENT_METHODS:
        return None, (jsonify({"error": "metodo de pago invalido"}), 400)
    return {"name": name, "amount": amount, "frequency": frequency, "category": category, "payment_method": payment_method}, None

@app.route("/api/recurring", methods=["GET", "POST", "OPTIONS"], strict_slashes=False)
def recurring():
    if request.method == "GET":
        month = request.args.get("month") or datetime.now().strftime("%Y-%m")
        with db_session() as conn:
            rows = conn.execute(
                "SELECT * FROM recurring_expenses WHERE active = 1 ORDER BY name"
            ).fetchall()
            result = []
            for r in rows:
                item = dict(r)
                start, end = _period_bounds(month, r["frequency"])
                paid = conn.execute(
                    "SELECT * FROM recurring_payments WHERE recurring_id=? AND month BETWEEN ? AND ? ORDER BY month LIMIT 1",
                    (r["id"], start, end),
                ).fetchone()
                item["paid"] = bool(paid)
                item["paid_month"] = paid["month"] if paid else None
                item["covered_other_month"] = bool(paid and paid["month"] != month)
                result.append(item)
        return jsonify(result)

    # POST - crear recurrente
    data = request.get_json(force=True, silent=True) or {}
    values, error = _validate_recurring_data(data)
    if error:
        return error
    created_at = datetime.now().isoformat()
    with db_session() as conn:
        cur = conn.execute(
            "INSERT INTO recurring_expenses (name, amount, frequency, category, payment_method, active, created_at) VALUES (?, ?, ?, ?, ?, 1, ?)",
            (values["name"], values["amount"], values["frequency"], values["category"], values["payment_method"], created_at),
        )
        new_id = cur.lastrowid
        row = conn.execute("SELECT * FROM recurring_expenses WHERE id = ?", (new_id,)).fetchone()
    return jsonify(dict(row)), 201


@app.route("/api/recurring/<int:recurring_id>", methods=["PUT", "DELETE", "OPTIONS"], strict_slashes=False)
def delete_recurring(recurring_id):
    if request.method == "PUT":
        values, error = _validate_recurring_data(request.get_json(force=True, silent=True) or {})
        if error:
            return error
        with db_session() as conn:
            cur = conn.execute("UPDATE recurring_expenses SET name=?, amount=?, frequency=?, category=?, payment_method=? WHERE id=? AND active=1", (values["name"], values["amount"], values["frequency"], values["category"], values["payment_method"], recurring_id))
            if cur.rowcount == 0:
                return jsonify({"error": "no encontrado"}), 404
            row = conn.execute("SELECT * FROM recurring_expenses WHERE id=?", (recurring_id,)).fetchone()
        return jsonify(dict(row))
    with db_session() as conn:
        conn.execute("DELETE FROM recurring_payments WHERE recurring_id = ?", (recurring_id,))
        cur = conn.execute("DELETE FROM recurring_expenses WHERE id = ?", (recurring_id,))
        if cur.rowcount == 0:
            return jsonify({"error": "no encontrado"}), 404
    return "", 204


@app.route(
    "/api/recurring/<int:recurring_id>/pay",
    methods=["POST", "OPTIONS"],
    strict_slashes=False,
)
def pay_recurring(recurring_id):
    data = request.get_json(force=True, silent=True) or {}
    month = data.get("month") or datetime.now().strftime("%Y-%m")
    paid = bool(data.get("paid", True))
    try:
        datetime.strptime(month + "-01", "%Y-%m-%d")
    except ValueError:
        return jsonify({"error": "mes invalido"}), 400

    with db_session() as conn:
        r = conn.execute(
            "SELECT * FROM recurring_expenses WHERE id = ? AND active = 1",
            (recurring_id,),
        ).fetchone()
        if not r:
            return jsonify({"error": "recurrente no encontrado"}), 404

        start, end = _period_bounds(month, r["frequency"])
        existing = conn.execute("SELECT * FROM recurring_payments WHERE recurring_id=? AND month BETWEEN ? AND ?", (recurring_id, start, end)).fetchone()

        if paid:
            if existing:
                return jsonify({"error": "ya pagado en este periodo"}), 409
            # Crear gasto real en expenses para este mes
            date = month + "-01"
            created_at = datetime.now().isoformat()
            expense = conn.execute(
                "INSERT INTO expenses (amount, category, note, date, created_at, payment_method) "
                "VALUES (?, ?, ?, ?, ?, ?)",
                (r["amount"], r["category"], r["name"], date, created_at, r["payment_method"]),
            )
            conn.execute(
                "INSERT INTO recurring_payments (recurring_id, month, paid, paid_at, expense_id) VALUES (?, ?, 1, ?, ?)",
                (recurring_id, month, created_at, expense.lastrowid),
            )
        else:
            if not existing or existing["month"] != month:
                return jsonify({"error": "no estaba pagado"}), 409
            if existing["expense_id"]:
                conn.execute("DELETE FROM expenses WHERE id=?", (existing["expense_id"],))
            conn.execute("DELETE FROM recurring_payments WHERE id=?", (existing["id"],))
    return "", 204


if __name__ == "__main__":
    debug = os.environ.get("FLASK_DEBUG", "").lower() in ("1", "true", "yes")
    app.run(host="0.0.0.0", port=int(os.environ.get("PORT", 5000)), debug=debug)
