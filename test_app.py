import http.client
import io
import json
import os
import re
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
        for path, expected_code in [("/", 200), ("/style.css", 200), ("/manifest.webmanifest", 200), ("/sw.js", 200)]:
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

        # Budgets are per month (no hay nada hacia atrás)
        self.assertEqual(self.client.get("/api/budgets?month=2026-11").get_json()["items"], [])

        # Hacia adelante se arrastran desde el mes anterior más reciente
        carried = self.client.get("/api/budgets?month=2027-01").get_json()["items"]
        self.assertEqual([(i["category"], i["amount"]) for i in carried], [("Comida", 40000)])
        self.assertEqual(carried[0]["spent"], 0)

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

    def test_months_with_data(self):
        # Sin datos: lista vacia
        self.assertEqual(self.client.get("/api/months").get_json()["months"], [])
        # Gasto en 2025-12 y presupuesto en 2026-03 (sin gastos) deben aparecer
        self.client.post(
            "/api/expenses",
            json={"amount": 99000, "category": "Otro", "date": "2025-12-20", "payment_method": "debito"},
        )
        self.client.put(
            "/api/budgets",
            json={"month": "2026-03", "items": [{"category": "Comida", "amount": 10000}]},
        )
        self.assertEqual(self.client.get("/api/months").get_json()["months"], ["2025-12", "2026-03"])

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

        # Todo (historial completo, incluye 2025)
        res_t = self.client.get("/api/export?period=todo&month=2026-12")
        self.assertEqual(res_t.status_code, 200)
        self.assertIn("gastos-historial.xlsx", res_t.headers.get("Content-Disposition", ""))
        wb_t = load_workbook(io.BytesIO(res_t.data))
        ws_t = wb_t["Movimientos"]
        self.assertEqual(ws_t.auto_filter.ref, "A1:E6")
        notes_t = [ws_t.cell(row=r, column=4).value for r in range(2, 7)]
        self.assertEqual(notes_t, ["Diciembre", "Octubre", "Abril", "Enero", "Año anterior"])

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

    def test_frontend_api_route_contract(self):
        src_dir = os.path.join(os.path.dirname(__file__), "src")
        files = sorted(f for f in os.listdir(src_dir) if f.endswith((".js", ".jsx")))
        js = "\n".join(open(os.path.join(src_dir, f), encoding="utf-8").read() for f in files)

        # Ensure no double /api prefix in api() calls
        self.assertNotIn('api("/api/', js)
        self.assertNotIn("api(`/api/", js)

        # Every api(...) call must address a real Flask API route.
        # Nota: url_map tiene un catch-all `static`, así que un path desconocido
        # "matchea" como static — por eso se descarta ese endpoint explícitamente.
        pattern = re.compile(r'api\(\s*[`"]([^`"]+)[`"](?:\s*,\s*\{([^}]*)\})?', re.MULTILINE)
        matches = pattern.findall(js)
        self.assertGreaterEqual(len(matches), 6)

        api_rules = [r.rule for r in app_module.app.url_map.iter_rules() if r.rule.startswith("/api")]
        self.assertTrue(api_rules)
        adapter = app_module.app.url_map.bind("")
        for raw_path, opts in matches:
            m = re.search(r'method:\s*["\']([A-Z]+)["\']', opts)
            method = m.group(1) if m else "GET"
            # Prefijo literal antes del primer ${...}: valida que exista una ruta /api
            literal = raw_path.split("${")[0].split("?")[0]
            full_path = "/api" + literal
            if "${" in raw_path:
                ok = any(rule.startswith(full_path) for rule in api_rules)
            else:
                try:
                    endpoint, _ = adapter.match(full_path, method=method)
                    ok = endpoint != "static"
                except Exception:
                    ok = False
            self.assertTrue(ok, f"Ruta sin soporte: {method} {full_path} (desde {raw_path})")


if __name__ == "__main__":
    unittest.main(verbosity=2)
