import http.client
import io
import json
import os
import re
import subprocess
import tempfile
import threading
import unittest
from openpyxl import load_workbook
from werkzeug.serving import make_server

import app as app_module


class BaseAppTestCase(unittest.TestCase):
    def setUp(self):
        fd, self.db_path = tempfile.mkstemp(suffix=".db")
        os.close(fd)
        app_module.DB_PATH = self.db_path
        app_module._initialized_db_path = None
        app_module.ensure_db()
        self.client = app_module.app.test_client()

    def tearDown(self):
        if os.path.exists(self.db_path):
            os.remove(self.db_path)


class StaticAndCorsTests(BaseAppTestCase):
    def test_static_files_served(self):
        for path, expected_code in [("/", 200), ("/app.js", 200), ("/style.css", 200)]:
            with self.client.get(path) as res:
                self.assertEqual(res.status_code, expected_code, path)

    def test_options_preflight_and_cors_headers(self):
        endpoints = [
            "/api/expenses",
            "/api/expenses/1",
            "/api/summary",
            "/api/recurring",
            "/api/recurring/1",
            "/api/recurring/1/pay",
        ]
        for ep in endpoints:
            res = self.client.options(ep)
            self.assertEqual(res.status_code, 200, ep)
            self.assertEqual(res.headers.get("Access-Control-Allow-Origin"), "*")
            self.assertIn("POST", res.headers.get("Access-Control-Allow-Methods", ""))
            self.assertIn("DELETE", res.headers.get("Access-Control-Allow-Methods", ""))


class ExpensesApiTests(BaseAppTestCase):
    def test_expenses_crud_and_summary(self):
        # Empty month
        res = self.client.get("/api/expenses?month=2026-12")
        self.assertEqual(res.status_code, 200)
        self.assertEqual(res.get_json(), [])

        # Create debit and credit expenses
        r1 = self.client.post(
            "/api/expenses",
            json={
                "amount": 12500,
                "category": "Comida",
                "note": "Almuerzo",
                "date": "2026-12-05",
                "payment_method": "debito",
            },
        )
        self.assertEqual(r1.status_code, 201)
        e1 = r1.get_json()
        self.assertEqual(e1["amount"], 12500)
        self.assertEqual(e1["payment_method"], "debito")

        r2 = self.client.post(
            "/api/expenses",
            json={
                "amount": 30000,
                "category": "Transporte",
                "note": "Bencina",
                "date": "2026-12-06",
                "payment_method": "credito",
            },
        )
        self.assertEqual(r2.status_code, 201)

        # List & summary
        lst = self.client.get("/api/expenses?month=2026-12").get_json()
        self.assertEqual(len(lst), 2)
        self.assertEqual(lst[0]["note"], "Bencina")  # ordered by date DESC

        summary = self.client.get("/api/summary?month=2026-12").get_json()
        self.assertEqual(summary["total"], 42500)
        self.assertEqual(len(summary["categories"]), 2)

        # Delete
        d = self.client.delete(f"/api/expenses/{e1['id']}")
        self.assertEqual(d.status_code, 204)
        self.assertEqual(self.client.delete(f"/api/expenses/{e1['id']}").status_code, 404)

    def test_expenses_validation(self):
        cases = [
            ({}, 400),
            ({"amount": 0, "date": "2026-12-01"}, 400),
            ({"amount": -500, "date": "2026-12-01"}, 400),
            ({"amount": "abc", "date": "2026-12-01"}, 400),
            ({"amount": 1000}, 400),
            ({"amount": 1000, "date": "2026-99-99"}, 400),
        ]
        for payload, code in cases:
            res = self.client.post("/api/expenses", json=payload)
            self.assertEqual(res.status_code, code, payload)

        # Invalid raw JSON should still return 400 JSON, not crash
        res = self.client.post(
            "/api/expenses", data="not-json", content_type="application/json"
        )
        self.assertEqual(res.status_code, 400)


class RecurringApiTests(BaseAppTestCase):
    def test_recurring_lifecycle_and_month_isolation(self):
        # Initially empty
        res = self.client.get("/api/recurring?month=2026-12")
        self.assertEqual(res.status_code, 200)
        self.assertEqual(res.get_json(), [])

        # Create recurring
        r = self.client.post(
            "/api/recurring",
            json={"name": "Agua", "amount": 18500, "frequency": "Mensual"},
        )
        self.assertEqual(r.status_code, 201)
        rec = r.get_json()
        self.assertEqual(rec["name"], "Agua")
        self.assertEqual(rec["amount"], 18500)
        rec_id = rec["id"]

        # Pay for 2026-12
        pay = self.client.post(
            f"/api/recurring/{rec_id}/pay",
            json={"month": "2026-12", "paid": True},
        )
        self.assertEqual(pay.status_code, 204)

        # Duplicate pay returns 409
        dup = self.client.post(
            f"/api/recurring/{rec_id}/pay",
            json={"month": "2026-12", "paid": True},
        )
        self.assertEqual(dup.status_code, 409)

        # Paid in 2026-12, unpaid in 2026-11
        dec = self.client.get("/api/recurring?month=2026-12").get_json()
        nov = self.client.get("/api/recurring?month=2026-11").get_json()
        self.assertTrue(dec[0]["paid"])
        self.assertFalse(nov[0]["paid"])

        # Payment created a real expense in 2026-12
        exps = self.client.get("/api/expenses?month=2026-12").get_json()
        self.assertEqual(len(exps), 1)
        self.assertEqual(exps[0]["category"], "Recurrente")
        self.assertEqual(exps[0]["note"], "Agua")
        self.assertEqual(exps[0]["amount"], 18500)

        # Unpay removes payment and generated expense
        unpay = self.client.post(
            f"/api/recurring/{rec_id}/pay",
            json={"month": "2026-12", "paid": False},
        )
        self.assertEqual(unpay.status_code, 204)
        self.assertEqual(self.client.get("/api/expenses?month=2026-12").get_json(), [])
        self.assertFalse(self.client.get("/api/recurring?month=2026-12").get_json()[0]["paid"])

        # Unpay again -> 409
        self.assertEqual(
            self.client.post(
                f"/api/recurring/{rec_id}/pay",
                json={"month": "2026-12", "paid": False},
            ).status_code,
            409,
        )

        # Delete recurring
        self.assertEqual(self.client.delete(f"/api/recurring/{rec_id}").status_code, 204)
        self.assertEqual(self.client.delete(f"/api/recurring/{rec_id}").status_code, 404)

    def test_recurring_validation_and_errors(self):
        for payload in [
            {},
            {"name": "   ", "amount": 1000},
            {"name": "Luz", "amount": 0},
            {"name": "Luz", "amount": -10},
            {"name": "Luz", "amount": "abc"},
        ]:
            res = self.client.post("/api/recurring", json=payload)
            self.assertEqual(res.status_code, 400, payload)

        # Non-existent recurring pay -> 404
        res = self.client.post("/api/recurring/999/pay", json={"month": "2026-12", "paid": True})
        self.assertEqual(res.status_code, 404)

        # Invalid month -> 400
        res = self.client.post("/api/recurring/1/pay", json={"month": "invalid", "paid": True})
        self.assertEqual(res.status_code, 400)


class EnhancedFeaturesApiTests(BaseAppTestCase):
    def test_categories_edits_and_payment_summary(self):
        initial = self.client.get("/api/categories").get_json()
        self.assertGreaterEqual(len(initial), 6)
        created = self.client.post("/api/categories", json={"name": "Mascotas"})
        self.assertEqual(created.status_code, 201)
        category_id = created.get_json()["id"]
        expense = self.client.post("/api/expenses", json={"amount": 5000, "category": "Mascotas", "note": "Comida", "date": "2026-12-05", "payment_method": "credito"}).get_json()
        self.assertEqual(self.client.put(f"/api/categories/{category_id}", json={"name": "Animales"}).status_code, 200)
        self.assertEqual(self.client.get("/api/expenses?month=2026-12").get_json()[0]["category"], "Animales")
        edited = self.client.put(f"/api/expenses/{expense['id']}", json={"amount": 7000, "category": "Animales", "note": "Veterinario", "date": "2026-12-06", "payment_method": "debito"})
        self.assertEqual(edited.status_code, 200)
        self.assertEqual(edited.get_json()["amount"], 7000)
        self.client.post("/api/expenses", json={"amount": 3000, "category": "Comida", "date": "2026-11-02", "payment_method": "debito"})
        summary = self.client.get("/api/summary?month=2026-12").get_json()
        self.assertEqual(summary["by_payment_method"], {"debito": 7000, "credito": 0})
        self.assertEqual(summary["prev_month"]["diff"], 4000)
        self.assertEqual(self.client.delete(f"/api/categories/{category_id}").status_code, 409)

    def test_recurring_period_coverage_and_exact_expense_link(self):
        rec = self.client.post("/api/recurring", json={"name": "Seguro", "amount": 10000, "frequency": "Trimestral", "category": "Servicios", "payment_method": "credito"}).get_json()
        rec_id = rec["id"]
        self.assertEqual(self.client.post(f"/api/recurring/{rec_id}/pay", json={"month": "2026-10", "paid": True}).status_code, 204)
        november = self.client.get("/api/recurring?month=2026-11").get_json()[0]
        self.assertTrue(november["paid"])
        self.assertTrue(november["covered_other_month"])
        self.assertEqual(november["paid_month"], "2026-10")
        self.assertEqual(self.client.post(f"/api/recurring/{rec_id}/pay", json={"month": "2026-11", "paid": True}).status_code, 409)
        expense = self.client.get("/api/expenses?month=2026-10").get_json()[0]
        self.assertEqual((expense["category"], expense["payment_method"]), ("Servicios", "credito"))
        self.assertEqual(self.client.post(f"/api/recurring/{rec_id}/pay", json={"month": "2026-10", "paid": False}).status_code, 204)
        self.assertEqual(self.client.get("/api/expenses?month=2026-10").get_json(), [])


class BudgetAndTrendApiTests(BaseAppTestCase):
    def test_budget_set_spent_and_clear(self):
        self.client.post(
            "/api/expenses",
            json={"amount": 30000, "category": "Comida", "date": "2026-12-05", "payment_method": "debito"},
        )
        res = self.client.put(
            "/api/budgets",
            json={
                "month": "2026-12",
                "items": [
                    {"category": "Comida", "amount": 50000},
                    {"category": "Transporte", "amount": 20000},
                ],
            },
        )
        self.assertEqual(res.status_code, 200)

        data = self.client.get("/api/budgets?month=2026-12").get_json()
        self.assertEqual(len(data["items"]), 2)
        comida = next(i for i in data["items"] if i["category"] == "Comida")
        self.assertEqual((comida["spent"], comida["remaining"]), (30000, 20000))
        self.assertAlmostEqual(comida["pct"], 0.6)

        # Update one, clear the other with amount 0
        self.client.put(
            "/api/budgets",
            json={
                "month": "2026-12",
                "items": [
                    {"category": "Comida", "amount": 40000},
                    {"category": "Transporte", "amount": 0},
                ],
            },
        )
        data = self.client.get("/api/budgets?month=2026-12").get_json()
        self.assertEqual([(i["category"], i["amount"]) for i in data["items"]], [("Comida", 40000)])

        # Budgets are per month
        self.assertEqual(self.client.get("/api/budgets?month=2026-11").get_json()["items"], [])

        # Validation
        self.assertEqual(self.client.get("/api/budgets?month=bad").status_code, 400)
        self.assertEqual(
            self.client.put(
                "/api/budgets",
                json={"month": "2026-12", "items": [{"category": "Comida", "amount": -1}]},
            ).status_code,
            400,
        )
        self.assertEqual(self.client.put("/api/budgets", json={"month": "2026-12"}).status_code, 400)

    def test_category_rename_moves_budget(self):
        category_id = self.client.post("/api/categories", json={"name": "Mascotas"}).get_json()["id"]
        self.client.put(
            "/api/budgets",
            json={"month": "2026-12", "items": [{"category": "Mascotas", "amount": 10000}]},
        )
        self.assertEqual(self.client.put(f"/api/categories/{category_id}", json={"name": "Animales"}).status_code, 200)
        items = self.client.get("/api/budgets?month=2026-12").get_json()["items"]
        self.assertEqual(items[0]["category"], "Animales")

    def test_trend_last_months(self):
        for date, amount in [("2026-07-10", 1000), ("2026-09-10", 3000), ("2026-12-09", 5000)]:
            self.client.post(
                "/api/expenses",
                json={"amount": amount, "category": "Otro", "date": date, "payment_method": "debito"},
            )
        data = self.client.get("/api/trend?months=6&month=2026-12").get_json()
        self.assertEqual(
            [m["month"] for m in data["months"]],
            ["2026-07", "2026-08", "2026-09", "2026-10", "2026-11", "2026-12"],
        )
        self.assertEqual([m["total"] for m in data["months"]], [1000, 0, 3000, 0, 0, 5000])
        self.assertEqual(data["max"], 5000)

        # Crosses the year boundary
        jan = self.client.get("/api/trend?months=3&month=2026-01").get_json()
        self.assertEqual([m["month"] for m in jan["months"]], ["2025-11", "2025-12", "2026-01"])

        self.assertEqual(self.client.get("/api/trend?month=bad").status_code, 400)


class ExportApiTests(BaseAppTestCase):
    def _seed(self):
        samples = [
            {"amount": 10000, "category": "Comida", "note": "Enero", "date": "2026-01-10", "payment_method": "debito"},
            {"amount": 20000, "category": "Transporte", "note": "Abril", "date": "2026-04-15", "payment_method": "credito"},
            {"amount": 30000, "category": "Servicios", "note": "Octubre", "date": "2026-10-05", "payment_method": "debito"},
            {"amount": 40000, "category": "Comida", "note": "Diciembre", "date": "2026-12-09", "payment_method": "credito"},
            {"amount": 99000, "category": "Otro", "note": "Año anterior", "date": "2025-12-20", "payment_method": "debito"},
        ]
        for s in samples:
            r = self.client.post("/api/expenses", json=s)
            self.assertEqual(r.status_code, 201)

    def test_export_mensual_trimestral_anual_xlsx(self):
        self._seed()

        # Mensual (2026-12 -> 1 row, 40000)
        res_m = self.client.get("/api/export?period=mensual&month=2026-12")
        self.assertEqual(res_m.status_code, 200)
        self.assertIn("gastos-2026-12.xlsx", res_m.headers.get("Content-Disposition", ""))
        wb_m = load_workbook(io.BytesIO(res_m.data))
        self.assertEqual(wb_m.sheetnames, ["Movimientos", "Resumen"])
        ws_m = wb_m["Movimientos"]
        self.assertEqual(ws_m.freeze_panes, "A2")
        self.assertEqual(ws_m.auto_filter.ref, "A1:E2")
        self.assertEqual(ws_m["D2"].value, "Diciembre")
        self.assertEqual(ws_m["C2"].value, "Crédito")
        self.assertEqual(ws_m["E2"].value, 40000)
        self.assertEqual(ws_m["E2"].number_format, "$#,##0")
        self.assertEqual(ws_m["E3"].value, "=SUBTOTAL(9,E2:E2)")

        # Trimestral (2026-12 -> Q4: Oct + Dec -> 2 rows)
        res_q = self.client.get("/api/export?period=trimestral&month=2026-12")
        self.assertEqual(res_q.status_code, 200)
        self.assertIn("gastos-2026-Q4.xlsx", res_q.headers.get("Content-Disposition", ""))
        wb_q = load_workbook(io.BytesIO(res_q.data))
        ws_q = wb_q["Movimientos"]
        self.assertEqual(ws_q.auto_filter.ref, "A1:E3")
        self.assertEqual([ws_q["D2"].value, ws_q["D3"].value], ["Diciembre", "Octubre"])
        self.assertEqual(ws_q["E4"].value, "=SUBTOTAL(9,E2:E3)")
        ws_q_sum = wb_q["Resumen"]
        self.assertEqual(ws_q_sum.auto_filter.ref, "A1:E3")
        self.assertEqual(ws_q_sum["E2"].number_format, "0.0%")
        self.assertEqual(len(ws_q_sum._charts), 2)

        # Anual (2026 -> 4 rows, excludes 2025)
        res_y = self.client.get("/api/export?period=anual&month=2026-12")
        self.assertEqual(res_y.status_code, 200)
        self.assertIn("gastos-2026.xlsx", res_y.headers.get("Content-Disposition", ""))
        wb_y = load_workbook(io.BytesIO(res_y.data))
        ws_y = wb_y["Movimientos"]
        self.assertEqual(ws_y.auto_filter.ref, "A1:E5")
        notes = [ws_y.cell(row=r, column=4).value for r in range(2, 6)]
        self.assertEqual(notes, ["Diciembre", "Octubre", "Abril", "Enero"])
        self.assertEqual(len(wb_y["Resumen"]._charts), 2)

    def test_export_empty_and_validation(self):
        # Empty month returns valid workbook with filter header and no broken charts
        res_empty = self.client.get("/api/export?period=mensual&month=2026-06")
        self.assertEqual(res_empty.status_code, 200)
        wb = load_workbook(io.BytesIO(res_empty.data))
        self.assertEqual(wb["Movimientos"].auto_filter.ref, "A1:E1")
        self.assertEqual(wb["Movimientos"]["E2"].value, 0)
        self.assertEqual(len(wb["Resumen"]._charts), 0)

        # Invalid period / month -> 400
        self.assertEqual(self.client.get("/api/export?period=semanal&month=2026-12").status_code, 400)
        self.assertEqual(self.client.get("/api/export?period=anual&month=bad").status_code, 400)

        # CORS headers
        opt = self.client.options("/api/export")
        self.assertEqual(opt.status_code, 200)
        self.assertIn("Content-Disposition", opt.headers.get("Access-Control-Expose-Headers", ""))


class LiveHttpAndFrontendTests(BaseAppTestCase):
    def test_live_http_server_recurring_flow(self):
        server = make_server("127.0.0.1", 0, app_module.app)
        port = server.server_port
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            conn = http.client.HTTPConnection("127.0.0.1", port, timeout=5)
            # Preflight OPTIONS
            conn.request("OPTIONS", "/api/recurring")
            r = conn.getresponse()
            r.read()
            self.assertEqual(r.status, 200)

            # POST /api/recurring (must NOT return 405!)
            body = json.dumps({"name": "Internet", "amount": 25000, "frequency": "Mensual"})
            conn.request("POST", "/api/recurring", body=body, headers={"Content-Type": "application/json"})
            r = conn.getresponse()
            data = json.loads(r.read().decode())
            self.assertEqual(r.status, 201)
            rec_id = data["id"]

            # POST /api/recurring/<id>/pay (must NOT reset connection or 405!)
            pay_body = json.dumps({"month": "2026-12", "paid": True})
            conn.request(
                "POST",
                f"/api/recurring/{rec_id}/pay",
                body=pay_body,
                headers={"Content-Type": "application/json"},
            )
            r = conn.getresponse()
            r.read()
            self.assertEqual(r.status, 204)

            # GET /api/summary reflects paid recurring
            conn.request("GET", "/api/summary?month=2026-12")
            r = conn.getresponse()
            summary = json.loads(r.read().decode())
            self.assertEqual(r.status, 200)
            self.assertEqual(summary["total"], 25000)

            # DELETE /api/recurring/<id>
            conn.request("DELETE", f"/api/recurring/{rec_id}")
            r = conn.getresponse()
            r.read()
            self.assertEqual(r.status, 204)
            conn.close()
        finally:
            server.shutdown()
            server.server_close()

    def test_frontend_js_syntax_and_api_route_contract(self):
        js_path = os.path.join(os.path.dirname(__file__), "static", "app.js")
        with open(js_path, "r", encoding="utf-8") as f:
            js = f.read()

        # Syntax check via Node
        proc = subprocess.run(["node", "--check", js_path], capture_output=True, text=True)
        self.assertEqual(proc.returncode, 0, proc.stderr)

        # Ensure no double /api prefix in api() calls
        self.assertNotIn('api("/api/', js)
        self.assertNotIn("api(`/api/", js)

        # Verify every api(...) call in app.js maps to a Flask route supporting its method
        pattern = re.compile(r'api\(\s*[`"]([^`"]+)[`"](?:\s*,\s*\{([^}]*)\})?', re.MULTILINE)
        matches = pattern.findall(js)
        self.assertGreaterEqual(len(matches), 6)

        adapter = app_module.app.url_map.bind("")
        for raw_path, opts in matches:
            path = re.sub(r"\$\{[^}]+\}", "1", raw_path)
            path_only = path.split("?")[0]
            full_path = "/api" + path_only
            m = re.search(r'method:\s*["\']([A-Z]+)["\']', opts)
            method = m.group(1) if m else "GET"
            endpoint, _ = adapter.match(full_path, method=method)
            self.assertIsNotNone(endpoint, f"Unmatched frontend route: {method} {full_path}")

    def test_frontend_app_js_e2e_against_live_server(self):
        server = make_server("127.0.0.1", 0, app_module.app)
        port = server.server_port
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        js_path = os.path.join(os.path.dirname(__file__), "static", "app.js")
        node_script = r"""
const fs = require("fs");
const vm = require("vm");
const assert = require("assert");

const baseUrl = process.argv[1];
const appJs = fs.readFileSync(process.argv[2], "utf8");

class FakeEl {
  constructor(tag = "div", id = "") {
    this.tagName = tag.toUpperCase();
    this.id = id;
    this.children = [];
    this.listeners = {};
    this.attrs = {};
    this.dataset = {};
    this.hidden = false;
    this.value = "";
    this.textContent = "";
    this.checked = false;
    this.disabled = false;
    this.classList = {
      _set: new Set(),
      add: (c) => this.classList._set.add(c),
      toggle: (c, force) => (force ? this.classList._set.add(c) : this.classList._set.delete(c)),
      contains: (c) => this.classList._set.has(c),
    };
    this._innerHTML = "";
  }
  get innerHTML() { return this._innerHTML; }
  set innerHTML(v) {
    this._innerHTML = v;
    if (v === "") this.children = [];
  }
  appendChild(el) { this.children.push(el); return el; }
  addEventListener(ev, fn) { (this.listeners[ev] ||= []).push(fn); }
  setAttribute(k, v) { this.attrs[k] = String(v); }
  getAttribute(k) { return this.attrs[k] ?? null; }
  querySelector(sel) { return this._find(sel); }
  _find(sel) {
    const cls = sel.startsWith(".") ? sel.slice(1) : null;
    for (const c of this.children) {
      if (cls && c.classList.contains(cls)) return c;
      if (!cls && sel === 'input[type="date"]' && c.attrs.type === "date") return c;
      const found = c._find(sel);
      if (found) return found;
    }
    return null;
  }
  showModal() { this.open = true; }
  close() { this.open = false; }
  reset() {
    if (this.id === "recurringForm") {
      this._fields.name = "";
      this._fields.amount = "";
    }
    if (this.id === "expenseForm") {
      this._fields.amount = "";
      this._fields.note = "";
    }
  }
  async dispatch(ev, extra = {}) {
    for (const fn of this.listeners[ev] || []) {
      await fn({ target: this, preventDefault() {}, ...extra });
    }
  }
}

const byId = {};
function reg(id, tag = "div") {
  const el = new FakeEl(tag, id);
  byId[id] = el;
  return el;
}

["monthSelect", "totalAmount", "expenseForm", "expenseList", "emptyState",
 "categoryList", "chartEmpty", "recurringForm", "recurringList", "recurringEmpty",
 "toast", "statTotal", "statCount", "totalEmpty", "date", "amount", "recAmount"].forEach((id) => reg(id));
byId.toast.hidden = true;

byId.pieChart = reg("pieChart", "canvas");
byId.pieChart.width = 280;
byId.pieChart.height = 280;
byId.pieChart.getContext = () => ({
  setTransform() {}, clearRect() {}, beginPath() {}, moveTo() {}, arc() {}, closePath() {}, fill() {}, stroke() {},
});

["budgetList", "budgetEmpty", "editBudgets", "budgetDialog", "budgetForm", "budgetFields"].forEach((id) => reg(id));
  const trendBars = [];
byId.trendChart = reg("trendChart", "canvas");
byId.trendChart.clientWidth = 640;
byId.trendChart.getContext = () => ({
  setTransform() {}, clearRect() {}, beginPath() {}, moveTo() {}, lineTo() {}, stroke() {}, fillText() {},
  fillRect: (x, y, w, h) => {
    if (h > 1) trendBars.push([x, y, w, h]);  // solo barras (not grid hairlines ni capa de base)
  },
});

byId.expenseForm._fields = { amount: "5.000", category: "Comida", note: "Cafe", date: "2026-12-09", paymentMethod: "debito" };
const expDate = new FakeEl("input");
expDate.attrs.type = "date";
byId.expenseForm.appendChild(expDate);

byId.recurringForm._fields = { name: "Agua", amount: "15.000", frequency: "Mensual" };

function makeRecurringRow() {
  const row = new FakeEl("li");
  const mk = (c) => { const e = new FakeEl("span"); e.classList.add(c); row.appendChild(e); return e; };
  mk("recurring-name");
  mk("recurring-meta");
  mk("recurring-amount");
  mk("recurring-checkbox");
  mk("btn--delete-recurring");
  return { children: [row] };
}
byId.recurringItem = { content: { cloneNode: () => makeRecurringRow() } };
byId.expenseItem = { content: { cloneNode: () => ({ children: [new FakeEl("li")] }) } };

const tabDesglose = reg("tab-desglose", "button");
tabDesglose.setAttribute("data-target", "panel-desglose");
const tabRec = reg("tab-recurrentes", "button");
tabRec.setAttribute("data-target", "panel-recurrentes");
const panels = [reg("panel-desglose"), reg("panel-recurrentes"), reg("panel-agregar"), reg("panel-total")];
const tabs = [tabDesglose, tabRec];
const exportBtns = ["mensual", "trimestral", "anual"].map((p) => {
  const b = new FakeEl("button");
  b.dataset.export = p;
  return b;
});
const downloaded = [];

const docListeners = {};
const sandbox = {
  console,
  setTimeout,
  clearTimeout,
  encodeURIComponent,
  confirm: () => true,
  URL: {
    createObjectURL: (blob) => { downloaded.push(blob); return "blob:test"; },
    revokeObjectURL: () => {},
  },
  FormData: class {
    constructor(form) { this.fields = form._fields || {}; }
    get(k) { return this.fields[k] ?? null; }
  },
  fetch: (url, opts) => globalThis.fetch(url.startsWith("/") ? baseUrl + url : url, opts),
  document: {
    body: { appendChild() {} },
    getElementById: (id) => byId[id] || null,
    createElement: (tag) => {
      const el = new FakeEl(tag);
      el.click = () => {};
      el.remove = () => {};
      return el;
    },
    querySelectorAll: (sel) => (
      sel === ".tab" ? tabs :
      sel === ".tab-panel" ? panels :
      sel === "[data-export]" ? exportBtns : []
    ),
    addEventListener: (ev, fn) => { (docListeners[ev] ||= []).push(fn); },
  },
};

vm.runInNewContext(appJs, sandbox);

(async () => {
  for (const fn of docListeners.DOMContentLoaded || []) await fn();
  await new Promise((r) => setTimeout(r, 100));

  // Presupuesto: estado vacio, modal, guardado y barra renderizada
  assert.strictEqual(byId.budgetEmpty.hidden, false, "Sin presupuestos debe verse el estado vacio");
  assert.ok(byId.budgetFields.innerHTML.length >= 0, "budgetFields debe existir");
  await byId.editBudgets.dispatch("click");
  assert.strictEqual(byId.budgetDialog.open, true, "El modal de presupuesto debe abrirse");
  assert.ok(byId.budgetFields.innerHTML.includes('name="Comida"'), "El modal lista las categorias: " + byId.budgetFields.innerHTML.slice(0, 200));
  byId.budgetForm._fields = { Comida: "50.000" };
  await byId.budgetForm.dispatch("submit");
  await new Promise((r) => setTimeout(r, 250));
  assert.strictEqual(byId.toast.hidden, true, "Toast oculto tras guardar presupuesto: " + byId.toast.textContent);
  assert.strictEqual(byId.budgetDialog.open, false, "El modal se cierra al guardar");
  assert.strictEqual(byId.budgetList.children.length, 1, "Debe renderizarse una barra de presupuesto");
  const budgetHtml = byId.budgetList.children[0].innerHTML;
  assert.ok(budgetHtml.includes("Comida"), budgetHtml);
  assert.ok(budgetHtml.includes("0 / 50.000"), "Gasto/tope formateado: " + budgetHtml);
  assert.ok(budgetHtml.includes("Quedan $50.000 CLP"), "Restante formateado: " + budgetHtml);
  assert.strictEqual(byId.budgetEmpty.hidden, true, "Con presupuesto se oculta el estado vacio");

  // Tendencia: 6 barras por render
  assert.ok(trendBars.length >= 6, "La tendencia debe dibujar barras: " + trendBars.length);
  assert.strictEqual(trendBars.length % 6, 0, "Deben dibujarse 6 barras por render: " + trendBars.length);

  // Switch to Recurrentes tab
  await tabRec.dispatch("click");
  await new Promise((r) => setTimeout(r, 100));
  assert.strictEqual(byId.recurringEmpty.hidden, false, "Initially recurringEmpty should be visible");

  // Submit recurring form (previously threw 405!)
  await byId.recurringForm.dispatch("submit");
  await new Promise((r) => setTimeout(r, 150));
  assert.strictEqual(byId.toast.hidden, true, "Toast should stay hidden (no 405 error): " + byId.toast.textContent);
  assert.strictEqual(byId.recurringList.children.length, 1, "One recurring row should be rendered");
  assert.strictEqual(byId.recurringList.children[0].querySelector(".recurring-name").textContent, "Agua");

  // Toggle paid checkbox (mark paid)
  const cb = byId.recurringList.children[0].querySelector(".recurring-checkbox");
  await cb.dispatch("change");
  await new Promise((r) => setTimeout(r, 150));
  assert.strictEqual(byId.toast.hidden, true, "Toast should stay hidden after pay: " + byId.toast.textContent);
  assert.ok(byId.totalAmount.textContent.includes("15.000"), "Header total should include paid recurring: " + byId.totalAmount.textContent);
  const cbPaid = byId.recurringList.children[0].querySelector(".recurring-checkbox");
  assert.strictEqual(cbPaid.checked, true, "Checkbox should remain checked after reload");
  assert.strictEqual(cbPaid.disabled, false, "Checkbox should remain enabled so user can untick");

  // Toggle paid checkbox back (unpay)
  await cbPaid.dispatch("change");
  await new Promise((r) => setTimeout(r, 150));
  assert.strictEqual(byId.toast.hidden, true, "Toast should stay hidden after unpay: " + byId.toast.textContent);
  assert.ok(byId.totalAmount.textContent.includes("$0 CLP"), "Header total should revert to $0 CLP: " + byId.totalAmount.textContent);
  const cbUnpaid = byId.recurringList.children[0].querySelector(".recurring-checkbox");
  assert.strictEqual(cbUnpaid.checked, false, "Checkbox should be unchecked after unpay");

  // Re-tick paid before adding regular expense
  await cbUnpaid.dispatch("change");
  await new Promise((r) => setTimeout(r, 150));
  assert.ok(byId.totalAmount.textContent.includes("15.000"), "Header total should be 15.000 again");

  // Add regular expense
  await byId.expenseForm.dispatch("submit");
  await new Promise((r) => setTimeout(r, 150));
  assert.ok(byId.totalAmount.textContent.includes("20.000"), "Header total should be 20.000: " + byId.totalAmount.textContent);

  // Export monthly, quarterly, annual Excel
  for (const btn of exportBtns) {
    await btn.dispatch("click");
  }
  await new Promise((r) => setTimeout(r, 150));
  assert.strictEqual(downloaded.length, 3, "All 3 export periods should produce a blob");
  for (const blob of downloaded) {
    assert.ok(blob.size > 1000, "Exported xlsx blob should be non-empty");
  }
  assert.strictEqual(byId.toast.hidden, true, "Toast should stay hidden after exports");

  // Delete recurring
  const delBtn = byId.recurringList.children[0].querySelector(".btn--delete-recurring");
  await delBtn.dispatch("click");
  await new Promise((r) => setTimeout(r, 150));
  assert.strictEqual(byId.recurringList.children.length, 0, "Recurring list should be empty after delete");
})().catch((err) => {
  console.error(err);
  process.exit(1);
});
"""
        try:
            proc = subprocess.run(
                ["node", "-e", node_script, f"http://127.0.0.1:{port}", js_path],
                capture_output=True,
                text=True,
                timeout=15,
            )
            self.assertEqual(proc.returncode, 0, f"STDOUT:\n{proc.stdout}\nSTDERR:\n{proc.stderr}")
        finally:
            server.shutdown()
            server.server_close()


if __name__ == "__main__":
    unittest.main(verbosity=2)
