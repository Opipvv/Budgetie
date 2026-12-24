import { useEffect, useRef, useState } from "react";
import { MetalFx, useMetalBend, setCursorLightConfig } from "metal-fx";

setCursorLightConfig({ cursor: false }); // sin reflejo del cursor en el shader

/* ---------- helpers (los mismos de app.js) ---------- */
const API = "/api";
const fmtCLPNumber = (n) => new Intl.NumberFormat("es-CL").format(n || 0);
const fmtCLP = (n) => `$${fmtCLPNumber(n)} CLP`;
const money = (v) => parseInt(String(v || "").replace(/\D/g, ""), 10) || 0;
const chip = (m) => (m === "credito" ? "Crédito" : "Débito");
const localYearMonth = (d = new Date()) =>
  `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}`;
const monthName = (ym) => {
  const [y, m] = ym.split("-").map(Number);
  return new Date(y, m - 1, 1).toLocaleDateString("es-CL", { month: "long", year: "numeric" });
};
const pref = (k) => {
  try { return localStorage.getItem("gastos:" + k); } catch { return null; }
};
const savePref = (k, v) => {
  try { localStorage.setItem("gastos:" + k, v); } catch {}
};

// El toast vive en App; api() lo dispara desde aquí (mismo flujo que app.js).
let toastHandler = null;
function showToast(msg, action) {
  if (toastHandler) toastHandler(msg, action);
}
async function api(path, opts = {}) {
  const r = await fetch(`${API}${path}`, {
    headers: { "Content-Type": "application/json", ...opts.headers },
    ...opts,
  });
  if (!r.ok) {
    const b = await r.json().catch(() => ({}));
    const e = new Error(b.error || `error ${r.status}`);
    showToast(e.message);
    throw e;
  }
  return r.status === 204 ? null : r.json();
}

const formatMoneyInput = (e) => {
  e.target.value = e.target.value.trim() ? money(e.target.value).toLocaleString("es-CL") : "";
};

const IconEdit = () => (
  <svg xmlns="http://www.w3.org/2000/svg" width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.5" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
    <path d="M21.174 6.812a1 1 0 0 0-3.986-3.987L3.842 16.174a2 2 0 0 0-.5.83l-1.321 4.352a.5.5 0 0 0 .623.622l4.353-1.32a2 2 0 0 0 .83-.497z" />
    <path d="m15 5 4 4" />
  </svg>
);
const IconX = () => (
  <svg xmlns="http://www.w3.org/2000/svg" width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.5" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
    <path d="M18 6 6 18" />
    <path d="m6 6 12 12" />
  </svg>
);

/* ---------- gráficos canvas ---------- */
function Donut({ summary, month, ready }) {
  const canvasRef = useRef(null);
  const cats = summary?.categories || [];
  useEffect(() => {
    const canvas = canvasRef.current;
    if (!canvas || !cats.length || !summary?.total) return;
    const ctx = canvas.getContext("2d");
    const z = 240;
    const dpr = (typeof window !== "undefined" && window.devicePixelRatio) || 1;
    canvas.width = canvas.height = z * dpr;
    ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
    const cx = 120, cy = 120, r = 104, lw = 16;
    ctx.clearRect(0, 0, z, z);
    ctx.lineWidth = lw;
    let start = -Math.PI / 2;
    cats.forEach((c, i) => {
      const a = (c.total / summary.total) * Math.PI * 2;
      const gap = Math.min(0.03, a / 4);
      ctx.beginPath();
      ctx.arc(cx, cy, r, start + gap, start + a - gap);
      ctx.strokeStyle = i ? "#566074" : "#e5484d";
      ctx.stroke();
      start += a;
    });
  }, [summary, cats]);
  return (
    <>
      <div className="chart-wrap" role="region" aria-label="Gastos por categoría del mes">
        <canvas id="pieChart" ref={canvasRef} width="280" height="280" hidden={!cats.length} role="img" aria-label="Gastos por categoría del mes" />
      </div>
      <div id="chartEmpty" className="empty" hidden={!ready || cats.length > 0}>
        {cats.length ? "" : `Nada registrado en ${monthName(month)}.`}
      </div>
      <div id="categoryList" className="category-list">
        {cats.map((c, i) => {
          const color = i ? "#566074" : "#e5484d";
          return (
            <div className="category-item" key={c.category}>
              <span className="category-name">
                <span className="category-dot" style={{ background: color }} />
                {c.category}{" "}
                <span className={`expense-keycap${c.payment_method === "credito" ? " expense-keycap--credito" : ""}`}>
                  {chip(c.payment_method)}
                </span>
              </span>
              <span className="category-total">
                {fmtCLP(c.total)}
                <span className="category-pct">{Math.round((c.total / summary.total) * 100)}%</span>
              </span>
            </div>
          );
        })}
      </div>
    </>
  );
}

function TrendChart({ trend }) {
  const canvasRef = useRef(null);
  const months = trend?.months || [];
  useEffect(() => {
    const canvas = canvasRef.current;
    if (!canvas || !months.length) return;
    const ctx = canvas.getContext("2d");
    const w = canvas.clientWidth || 640;
    const h = 180;
    const dpr = (typeof window !== "undefined" && window.devicePixelRatio) || 1;
    canvas.width = w * dpr;
    canvas.height = h * dpr;
    ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
    const max = Math.max(trend.max || 0, 1);
    const grid = 6;
    const labels = [];
    for (let g = 0; g <= grid; g++) labels.push(fmtCLPNumber(Math.round((max * g) / grid)));
    const padL = Math.max(24, Math.max(...labels.map((s) => s.length)) * 6 + 14);
    const padR = 28, padTop = 24, padBottom = 30;
    const plotH = h - padTop - padBottom;
    ctx.clearRect(0, 0, w, h);
    ctx.font = "10px ui-monospace, SFMono-Regular, Menlo, monospace";
    ctx.fillStyle = "rgba(238,240,245,0.05)";
    for (let g = 0; g <= grid; g++) ctx.fillRect(0, padTop + (plotH * g) / grid, w, 1);
    ctx.fillStyle = "#8b93a7";
    ctx.textAlign = "right";
    ctx.textBaseline = "middle";
    for (let g = 0; g <= grid; g++) ctx.fillText(labels[grid - g], padL - 8, padTop + (plotH * g) / grid);
    ctx.textAlign = "center";
    ctx.textBaseline = "alphabetic";
    const plotW = w - padL - padR;
    const baseY = padTop + plotH;
    const step = months.length > 1 ? plotW / (months.length - 1) : 0;
    const pts = months.map((m, i) => ({
      x: padL + i * step,
      y: baseY - (m.total / max) * plotH,
      m,
    }));
    // area bajo la linea
    ctx.beginPath();
    pts.forEach((p, i) => (i ? ctx.lineTo(p.x, p.y) : ctx.moveTo(p.x, p.y)));
    ctx.lineTo(pts[pts.length - 1].x, baseY);
    ctx.lineTo(pts[0].x, baseY);
    ctx.closePath();
    ctx.fillStyle = "rgba(163,169,184,0.10)";
    ctx.fill();
    // linea + puntos (ultimo mes en acento)
    ctx.beginPath();
    pts.forEach((p, i) => (i ? ctx.lineTo(p.x, p.y) : ctx.moveTo(p.x, p.y)));
    ctx.strokeStyle = "#a3a9b8";
    ctx.lineWidth = 2;
    ctx.lineJoin = "round";
    ctx.lineCap = "round";
    ctx.stroke();
    pts.forEach((p, i) => {
      const last = i === months.length - 1;
      ctx.beginPath();
      ctx.arc(p.x, p.y, last ? 4 : 3, 0, Math.PI * 2);
      ctx.fillStyle = last ? "#e5484d" : "#566074";
      ctx.fill();
      ctx.fillStyle = "#8b93a7";
      ctx.fillText(
        new Date(p.m.month + "-01T00:00:00").toLocaleDateString("es-CL", { month: "short" }),
        p.x,
        h - 10
      );
      if (p.m.total) {
        const lbl = fmtCLPNumber(p.m.total);
        if (last || lbl.length * 6 <= step - 4) {
          ctx.fillStyle = "#a3a9b8";
          ctx.fillText(lbl, p.x, p.y - 8);
        }
      }
    });
  }, [trend, months]);
  return (
    <div className="trend-wrap">
      <canvas id="trendChart" ref={canvasRef} width="640" height="180" role="img" aria-label="Gasto de los últimos 6 meses" />
    </div>
  );
}

/* ---------- app ---------- */
const TABS = [
  ["desglose", "Desglose", "panel-desglose"],
  ["agregar", "Agregar", "panel-agregar"],
  ["recurrentes", "Recurrentes", "panel-recurrentes"],
  ["total", "Total", "panel-total"],
];

export default function App() {
  const [currentMonth, setCurrentMonth] = useState(localYearMonth());
  const [reloadKey, setReloadKey] = useState(0);
  const [months, setMonths] = useState([]);
  const [categories, setCategories] = useState([]);
  const [expenses, setExpenses] = useState([]);
  const [summary, setSummary] = useState(null);
  const [budgets, setBudgets] = useState({ items: [] });
  const [trend, setTrend] = useState({ months: [], max: 0 });
  const [recurring, setRecurring] = useState([]);
  const [tab, setTab] = useState("desglose");
  const [toast, setToast] = useState(null);
  const [edit, setEdit] = useState(null);
  const [budgetValues, setBudgetValues] = useState(null);
  const [catOpen, setCatOpen] = useState(false);
  const [expCat, setExpCat] = useState("");
  const [amtError, setAmtError] = useState("");
  const [recError, setRecError] = useState(""); // "", "name" o "amount"
  const [movQ, setMovQ] = useState("");
  const [movSort, setMovSort] = useState("fecha"); // "fecha" | "monto"
  const [expPM, setExpPM] = useState("debito");
  const [paying, setPaying] = useState([]);
  const [busy, setBusy] = useState("");
  const [ready, setReady] = useState(false); // primer cargamento: sin vacios falsos ni $0 de mentira
  const [ask, setAsk] = useState(null); // { message, confirmLabel, onConfirm } para el dialogo de confirmacion
  const [promptCat, setPromptCat] = useState(null); // categoria en edicion para el dialogo de renombre
  const [promptValue, setPromptValue] = useState("");
  const [promptError, setPromptError] = useState("");

  const toastTimer = useRef();
  const amountRef = useRef();
  const editRef = useRef();
  const budgetRef = useRef();
  const catRef = useRef();
  const fileRef = useRef();
  const metalRef = useRef(null);
  const askRef = useRef();
  const promptRef = useRef();
  useMetalBend(metalRef); // cursor-driven liquid dent

  const showToastNow = (msg, action) => {
    clearTimeout(toastTimer.current);
    setToast({ msg, action });
    toastTimer.current = setTimeout(() => setToast(null), action ? 6000 : 2400);
  };
  toastHandler = showToastNow; // api() lo usa para reportar errores

  const refresh = () => setReloadKey((k) => k + 1);

  // meses con datos (una vez)
  useEffect(() => {
    (async () => {
      const set = new Set();
      for (let i = 11; i >= 0; i--) {
        const d = new Date();
        d.setMonth(d.getMonth() - i, 1);
        set.add(localYearMonth(d));
      }
      try {
        const r = await api("/months");
        (r.months || []).forEach((m) => set.add(m));
      } catch {}
      setMonths([...set].sort().reverse());
    })();
  }, []);

  // categorías + preferencias del formulario (una vez)
  useEffect(() => {
    api("/categories")
      .then((cs) => {
        setCategories(cs);
        const c = pref("lastCategory");
        setExpCat(c && cs.some((x) => x.name === c) ? c : cs[0]?.name || "");
        const p = pref("lastPM");
        setExpPM(p === "credito" ? "credito" : "debito");
      })
      .catch(() => {});
  }, []);

  // datos del mes (mes nuevo o refresh tras una mutación)
  useEffect(() => {
    const reqs = [
      api(`/expenses?month=${currentMonth}`).then(setExpenses).catch(() => {}),
      api(`/summary?month=${currentMonth}`).then(setSummary).catch(() => {}),
      api(`/budgets?month=${currentMonth}`).then(setBudgets).catch(() => {}),
      api(`/trend?months=6&month=${currentMonth}`).then(setTrend).catch(() => {}),
      api(`/recurring?month=${currentMonth}`).then(setRecurring).catch(() => {}),
    ];
    Promise.allSettled(reqs).then(() => setReady(true));
  }, [currentMonth, reloadKey]);

  // foco al abrir la pestaña Agregar
  useEffect(() => {
    if (tab === "agregar") amountRef.current?.focus();
  }, [tab]);

  // diálogos nativos
  useEffect(() => {
    const d = editRef.current;
    if (edit && d && !d.open) { d.showModal(); d.querySelector("input, select")?.focus(); }
  }, [edit]);
  useEffect(() => {
    const d = budgetRef.current;
    if (budgetValues && d && !d.open) { d.showModal(); d.querySelector("input, select")?.focus(); }
  }, [budgetValues]);
  useEffect(() => {
    const d = catRef.current;
    if (catOpen && d && !d.open) { d.showModal(); d.querySelector("input, select")?.focus(); }
  }, [catOpen]);
  // confirmacion en la app (reemplaza confirm() del navegador): foco en Cancelar por seguridad
  useEffect(() => {
    const d = askRef.current;
    if (ask && d && !d.open) { d.showModal(); d.querySelector(".btn--ghost")?.focus(); }
  }, [ask]);
  useEffect(() => {
    const d = promptRef.current;
    if (promptCat && d && !d.open) { d.showModal(); const i = d.querySelector("input"); i?.focus(); i?.select(); }
  }, [promptCat]);

  /* ----- acciones ----- */
  async function addExpense(e) {
    e.preventDefault();
    const f = new FormData(e.target);
    const p = {
      amount: money(f.get("amount")),
      category: f.get("category"),
      note: f.get("note"),
      date: f.get("date"),
      payment_method: f.get("paymentMethod"),
    };
    if (!p.amount) {
      setAmtError("Ingresa un monto mayor a 0");
      e.target.elements.amount.focus();
      e.target.elements.amount.select?.();
      return showToast("Ingresa un monto mayor a 0");
    }
    let x;
    try {
      x = await api("/expenses", { method: "POST", body: JSON.stringify(p) });
    } catch {
      return;
    }
    savePref("lastCategory", p.category);
    savePref("lastPM", p.payment_method);
    setCurrentMonth(x.date.slice(0, 7));
    e.target.elements.amount.value = "";
    e.target.elements.note.value = "";
    setAmtError("");
    showToast("Gasto guardado");
    e.target.elements.amount.focus();
    refresh();
  }

  async function addRecurring(e) {
    e.preventDefault();
    const f = new FormData(e.target);
    const p = {
      name: (f.get("name") || "").trim(),
      amount: money(f.get("amount")),
      frequency: f.get("frequency"),
      category: f.get("category"),
      payment_method: f.get("paymentMethod") || "debito",
    };
    if (!p.name || !p.amount) {
      const field = !p.name ? "name" : "amount";
      setRecError(field);
      const el = e.target.elements[field];
      el.focus();
      el.select?.();
      return showToast("Completa nombre y monto");
    }
    try {
      await api("/recurring", { method: "POST", body: JSON.stringify(p) });
    } catch {
      return;
    }
    e.target.reset();
    setRecError("");
    showToast("Recurrente guardado");
    refresh();
  }

  async function togglePay(id, paid) {
    setPaying((p) => [...p, id]);
    try {
      await api(`/recurring/${id}/pay`, { method: "POST", body: JSON.stringify({ month: currentMonth, paid }) });
      showToast(paid ? "Marcado como pagado" : "Pago desmarcado");
      refresh();
    } catch {
      setRecurring((xs) => [...xs]); // revierte el checkbox visual
    } finally {
      setPaying((p) => p.filter((x) => x !== id));
    }
  }

  async function deleteExpense(e) {
    try {
      await api(`/expenses/${e.id}`, { method: "DELETE" });
    } catch {
      return;
    }
    showToast("Gasto eliminado", () => restoreExpense(e));
    refresh();
  }
  async function restoreExpense(e) {
    try {
      await api("/expenses", {
        method: "POST",
        body: JSON.stringify({ amount: e.amount, category: e.category, note: e.note, date: e.date, payment_method: e.payment_method }),
      });
      showToast("Gasto restaurado");
      refresh();
    } catch {}
  }
  function deleteRecurring(x) {
    setAsk({
      message: `¿Eliminar el gasto recurrente “${x.name}”?`,
      confirmLabel: "Eliminar",
      onConfirm: async () => {
        try {
          await api(`/recurring/${x.id}`, { method: "DELETE" });
          showToast("Recurrente eliminado");
          refresh();
        } catch {}
      },
    });
  }

  async function openBudgets() {
    try {
      const b = await api(`/budgets?month=${currentMonth}`);
      const cur = {};
      b.items.forEach((i) => (cur[i.category] = i.amount));
      setBudgetValues(cur);
    } catch {}
  }
  async function saveBudgets(e) {
    e.preventDefault();
    const f = new FormData(e.target);
    const items = categories.map((c) => ({ category: c.name, amount: money(f.get(c.name)) }));
    try {
      await api("/budgets", { method: "PUT", body: JSON.stringify({ month: currentMonth, items }) });
    } catch {
      return;
    }
    budgetRef.current?.close();
    setBudgetValues(null);
    showToast("Presupuestos guardados");
    refresh();
  }

  async function saveEdit(e) {
    e.preventDefault();
    const p = Object.fromEntries(new FormData(e.target));
    p.amount = money(p.amount);
    try {
      const p2 = { method: "PUT", body: JSON.stringify(p) };
      if (edit.type === "expense") await api(`/expenses/${edit.item.id}`, p2);
      else await api(`/recurring/${edit.item.id}`, p2);
    } catch {
      return;
    }
    editRef.current?.close();
    setEdit(null);
    showToast("Cambios guardados");
    refresh();
  }

  function renameCategory(c) {
    setPromptValue(c.name);
    setPromptError("");
    setPromptCat(c);
  }
  async function saveRename(e) {
    e.preventDefault();
    const n = promptValue.trim();
    if (!n) {
      setPromptError("Agrega un nombre");
      promptRef.current?.querySelector("input")?.focus();
      return;
    }
    const c = promptCat;
    promptRef.current?.close();
    try {
      await api(`/categories/${c.id}`, { method: "PUT", body: JSON.stringify({ name: n }) });
    } catch {
      return;
    }
    api("/categories").then(setCategories).catch(() => {});
    refresh();
  }
  function removeCategory(c) {
    setAsk({
      message: `¿Eliminar la categoría “${c.name}”?`,
      confirmLabel: "Eliminar",
      onConfirm: async () => {
        try {
          await api(`/categories/${c.id}`, { method: "DELETE" });
        } catch {
          return;
        }
        api("/categories").then(setCategories).catch(() => {});
      },
    });
  }
  async function addCategory(e) {
    e.preventDefault();
    const i = e.target.elements.newCategory;
    if (!i.value.trim()) return;
    try {
      await api("/categories", { method: "POST", body: JSON.stringify({ name: i.value }) });
    } catch {
      return;
    }
    i.value = "";
    api("/categories").then(setCategories).catch(() => {});
  }

  async function exportExcel(period) {
    setBusy(period);
    try {
      const r = await fetch(`${API}/export?period=${period}&month=${currentMonth}`);
      if (!r.ok) throw Error("No se pudo exportar");
      const a = document.createElement("a");
      a.href = URL.createObjectURL(await r.blob());
      a.download = `gastos-${period === "todo" ? "historial" : currentMonth}.xlsx`;
      a.click();
      URL.revokeObjectURL(a.href);
    } catch (e) {
      showToast(e.message);
    } finally {
      setBusy("");
    }
  }
  async function downloadBackup() {
    setBusy("backup");
    try {
      const r = await fetch(`${API}/backup`);
      if (!r.ok) throw Error("No se pudo descargar");
      const a = document.createElement("a");
      a.href = URL.createObjectURL(await r.blob());
      a.download = `gastos-respaldo-${localYearMonth()}.json`;
      a.click();
      URL.revokeObjectURL(a.href);
      showToast("Respaldo descargado");
    } catch (e) {
      showToast(e.message);
    } finally {
      setBusy("");
    }
  }
  function restoreBackup(file) {
    if (!file) return;
    setAsk({
      message: "Esto reemplazará todos los datos actuales. ¿Continuar?",
      confirmLabel: "Restaurar",
      onConfirm: () => doRestore(file),
    });
  }
  async function doRestore(file) {
    try {
      const data = JSON.parse(await file.text());
      const r = await fetch(`${API}/backup/restore`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(data),
      });
      if (!r.ok) {
        const b = await r.json().catch(() => ({}));
        throw Error(b.error || "No se pudo restaurar");
      }
      showToast("Respaldo restaurado");
      api("/categories").then(setCategories).catch(() => {});
      refresh();
    } catch (e) {
      showToast(e.message);
    }
  }

  /* ----- derivados ----- */
  const total = summary?.total || 0;
  const prev = summary?.prev_month;
  const cats = summary?.categories || [];
  const today = `${localYearMonth()}-${String(new Date().getDate()).padStart(2, "0")}`;

  // movimientos del mes ya cargados: búsqueda + orden en cliente (sin tocar la API)
  const needle = movQ.trim().toLowerCase();
  const filteredExpenses = needle
    ? expenses.filter((e) => `${e.note || ""} ${e.category} ${e.date}`.toLowerCase().includes(needle))
    : expenses;
  const visibleExpenses =
    movSort === "monto" ? [...filteredExpenses].sort((a, b) => b.amount - a.amount) : filteredExpenses;

  // cereza: ¿cuánto queda libre y cómo cierra el mes al ritmo actual? (solo datos ya cargados)
  const isCurrentMonth = currentMonth === localYearMonth();
  const [curY, curM] = currentMonth.split("-").map(Number);
  const daysInMonth = new Date(curY, curM, 0).getDate();
  const elapsedDays = Math.min(new Date().getDate(), daysInMonth);
  const pendingRecurring = recurring
    .filter((r) => !r.paid && !r.covered_other_month)
    .reduce((s, r) => s + r.amount, 0);
  const dailyPace = Math.round(total / Math.max(1, elapsedDays));
  const projected = Math.round(dailyPace * daysInMonth) + pendingRecurring;
  const budgetItems = budgets.items.filter((it) => it.amount > 0);
  const freeBudget = budgetItems.reduce((s, it) => s + (it.amount - it.spent), 0);
  const daysLeftIncl = Math.max(1, daysInMonth - elapsedDays + 1);
  const dailyFree = freeBudget > 0 ? Math.floor(freeBudget / daysLeftIncl) : 0;
  const projectedFor = (spent) => Math.round((spent / Math.max(1, elapsedDays)) * daysInMonth);

  async function copySummary() {
    const lines = [
      `Gastos ${monthName(currentMonth)}: ${fmtCLP(total)} en ${expenses.length} ${expenses.length === 1 ? "gasto" : "gastos"}`,
      `Débito: ${fmtCLP(summary?.by_payment_method?.debito)}`,
      `Crédito: ${fmtCLP(summary?.by_payment_method?.credito)}`,
    ];
    if (isCurrentMonth && ready)
      lines.push(
        `Proyección al cierre: ${fmtCLP(projected)} (ritmo ${fmtCLP(dailyPace)}/día${pendingRecurring ? `, recurrentes pendientes ${fmtCLP(pendingRecurring)}` : ""}${dailyFree ? `, libre hoy ${fmtCLP(dailyFree)}/día` : ""})`
      );
    if (prev?.total)
      lines.push(`Vs ${prev.month}: ${prev.diff >= 0 ? "+" : ""}${fmtCLP(prev.diff)} (${prev.pct >= 0 ? "+" : ""}${Math.round(prev.pct * 100)}%)`);
    try {
      if (!navigator.clipboard) throw new Error("sin portapapeles");
      await navigator.clipboard.writeText(lines.join("\n"));
      showToast("Resumen copiado");
    } catch {
      showToast("No se pudo copiar el resumen");
    }
  }

  const panelCls = (id) => `tab-panel${tab === id ? "" : " hidden"}`;

  return (
    <>
      <header className="shell">
        <div className="header-row">
          <div className="month-picker">
            <label htmlFor="monthSelect">Mes</label>
            <select id="monthSelect" name="month" value={currentMonth} onChange={(e) => setCurrentMonth(e.target.value)}>
              {months.map((v) => (
                <option key={v} value={v}>
                  {new Date(v + "-01T00:00:00").toLocaleDateString("es-CL", { year: "numeric", month: "long" })}
                </option>
              ))}
            </select>
          </div>
          <div className="total">
            <span className="total-label">Total del mes</span>
            <span className="total-amount" id="totalAmount" aria-live="polite">{ready ? fmtCLP(total) : "—"}</span>
          </div>
        </div>
      </header>

      <nav className="tabs shell" role="tablist" aria-label="Secciones">
        {TABS.map(([id, label]) => (
          <button
            key={id}
            className="tab"
            role="tab"
            id={`tab-${id}`}
            aria-selected={tab === id}
            onClick={() => setTab(id)}
          >
            {label}
          </button>
        ))}
      </nav>

      <main className="shell" aria-busy={!ready}>
        {/* ---------- Desglose ---------- */}
        <section id="panel-desglose" className={panelCls("desglose")} aria-labelledby="tab-desglose">
          <h2 className="panel-title">División por categoría</h2>
          <Donut summary={summary} month={currentMonth} ready={ready} />
          <h3 className="panel-title section-subtitle">Presupuesto</h3>
          <div id="budgetEmpty" className="empty" hidden={!ready || budgets.items.length > 0}>
            Sin presupuestos definidos este mes.
          </div>
          <div id="budgetList" className="budget-list">
            {budgets.items.map((it) => {
              const over = it.spent > it.amount;
              const projectedCat = projectedFor(it.spent);
              const projectedOver = !over && isCurrentMonth && projectedCat > it.amount;
              const pct = Math.min(100, Math.round(it.amount ? (it.spent / it.amount) * 100 : 0));
              return (
                <div className={`budget-item${over ? " budget-item--over" : projectedOver ? " budget-item--projected" : ""}`} key={it.category}>
                  <div className="budget-head">
                    <span className="budget-name">{it.category}</span>
                    <span className="budget-figures">${fmtCLPNumber(it.spent)} / ${fmtCLPNumber(it.amount)}</span>
                  </div>
                  <div className="budget-bar">
                    <span className="budget-fill" style={{ width: `${pct}%` }} />
                  </div>
                  <div className="budget-meta">
                    {over
                      ? `Excedido en ${fmtCLP(it.spent - it.amount)}`
                      : projectedOver
                        ? `Proyectado: excede en ${fmtCLP(projectedCat - it.amount)}`
                        : `Quedan ${fmtCLP(it.remaining)}`}
                  </div>
                </div>
              );
            })}
          </div>
          <button type="button" id="editBudgets" className="btn btn--ghost budget-edit" onClick={openBudgets}>
            Definir presupuestos
          </button>
        </section>

        {/* ---------- Recurrentes ---------- */}
        <section id="panel-recurrentes" className={panelCls("recurrentes")} aria-labelledby="tab-recurrentes">
          <h2 className="panel-title">Gastos recurrentes</h2>
          <form id="recurringForm" className="field-group" noValidate onSubmit={addRecurring}>
            <div className="field">
              <label htmlFor="recName">Nombre</label>
              <input
                type="text" id="recName" name="name" required placeholder="Ej. Agua"
                aria-invalid={recError === "name"} aria-describedby={recError === "name" ? "recNameError" : undefined}
                onChange={() => { if (recError === "name") setRecError(""); }}
              />
              {recError === "name" && <p className="field-error" id="recNameError" role="alert">Agrega un nombre</p>}
            </div>
            <div className="field">
              <label htmlFor="recAmount">Monto (CLP)</label>
              <input
                type="text" id="recAmount" name="amount" inputMode="numeric" required placeholder="0"
                aria-invalid={recError === "amount"} aria-describedby={recError === "amount" ? "recAmountError" : undefined}
                onChange={(e) => { formatMoneyInput(e); if (recError === "amount") setRecError(""); }}
              />
              {recError === "amount" && <p className="field-error" id="recAmountError" role="alert">Ingresa un monto mayor a 0</p>}
            </div>
            <div className="field">
              <label htmlFor="recFrequency">Frecuencia</label>
              <select id="recFrequency" name="frequency">
                <option>Mensual</option>
                <option>Trimestral</option>
                <option>Anual</option>
              </select>
            </div>
            <div className="field">
              <label htmlFor="recCategory">Categoría</label>
              <select id="recCategory" name="category">
                {categories.map((c) => (
                  <option key={c.id}>{c.name}</option>
                ))}
              </select>
            </div>
            <div className="field">
              <label htmlFor="recPaymentMethod">Pago con</label>
              <select id="recPaymentMethod" name="paymentMethod">
                <option value="debito">Débito</option>
                <option value="credito">Crédito</option>
              </select>
            </div>
            <button type="submit" className="btn btn--primary btn--small">
              Agregar recurrente
            </button>
          </form>
          <div id="recurringEmpty" className="empty" hidden={!ready || recurring.length > 0}>
            No hay gastos recurrentes este mes.
          </div>
          <ul id="recurringList" className="recurring-list">
            {recurring.map((x) => (
              <li className="recurring-row" key={x.id}>
                <div className="recurring-info">
                  <span className="recurring-name">{x.name}</span>
                  <span className="recurring-meta">
                    {`${x.frequency} · ${x.category} · ${chip(x.payment_method)}${x.covered_other_month ? ` · Cubierto en ${x.paid_month}` : ""}`}
                  </span>
                </div>
                <span className="recurring-amount">{fmtCLP(x.amount)}</span>
                <label className="recurring-toggle">
                  <input
                    type="checkbox"
                    className="recurring-checkbox"
                    checked={!!x.paid}
                    disabled={x.covered_other_month || paying.includes(x.id)}
                    onChange={(e) => togglePay(x.id, e.target.checked)}
                  />
                  <span className="recurring-label">Pagado</span>
                </label>
                <button className="btn btn--edit-recurring" aria-label="Editar recurrente" onClick={() => setEdit({ type: "recurring", item: x })}>
                  <IconEdit />
                </button>
                <button className="btn btn--delete-recurring" aria-label="Eliminar recurrente" onClick={() => deleteRecurring(x)}>
                  <IconX />
                </button>
              </li>
            ))}
          </ul>
        </section>

        {/* ---------- Agregar ---------- */}
        <section id="panel-agregar" className={panelCls("agregar")} aria-labelledby="tab-agregar">
          <h2 className="panel-title">Agregar gasto</h2>
          <form id="expenseForm" noValidate onSubmit={addExpense}>
            <div className="field">
              <label htmlFor="amount">Monto (CLP)</label>
              <input
                type="text" id="amount" name="amount" inputmode="numeric" required placeholder="0" ref={amountRef}
                aria-invalid={!!amtError} aria-describedby={amtError ? "amountError" : undefined}
                onChange={(e) => { formatMoneyInput(e); if (amtError) setAmtError(""); }}
              />
              {amtError && <p className="field-error" id="amountError" role="alert">{amtError}</p>}
            </div>
            <div className="field">
              <label htmlFor="category">Categoría</label>
              <select id="category" name="category" value={expCat} onChange={(e) => setExpCat(e.target.value)}>
                {categories.map((c) => (
                  <option key={c.id}>{c.name}</option>
                ))}
              </select>
              <button type="button" id="manageCategories" className="text-action" onClick={() => setCatOpen(true)}>
                Gestionar categorías
              </button>
            </div>
            <div className="field">
              <label htmlFor="paymentMethod">Pago con</label>
              <select id="paymentMethod" name="paymentMethod" value={expPM} onChange={(e) => setExpPM(e.target.value)}>
                <option value="debito">Débito</option>
                <option value="credito">Crédito</option>
              </select>
            </div>
            <div className="field">
              <label htmlFor="date">Fecha</label>
              <input type="date" id="date" name="date" required defaultValue={today} />
            </div>
            <div className="field">
              <label htmlFor="note">Nota</label>
              <input type="text" id="note" name="note" placeholder="En qué gastaste" />
            </div>
            <MetalFx ref={metalRef} preset="chromatic" variant="circle" innerShadow strength={0.90} disableGlow style={{ width: "100%", background: "var(--color-accent)" }}>
              <button type="submit" className="btn btn--primary">
                Guardar gasto
              </button>
            </MetalFx>
          </form>
        </section>

        {/* ---------- Total ---------- */}
        <section id="panel-total" className={panelCls("total")} aria-labelledby="tab-total">
          <h2 className="panel-title">Resumen del mes</h2>
          {/* Efecto metal unificado sobre el bloque de estadísticas */}
          <MetalFx preset="silver" theme="dark" disableGlow strength={0.55} style={{ width: "100%" }}>
            <div className="stat-row">
              <div className="stat-card stat-card--primary">
                <span className="stat-label">Total gastado</span>
                <span className="stat-figure" id="statTotal">
                  <span className="stat-number">{ready ? `$${fmtCLPNumber(total)}` : "—"}</span> <span className="stat-unit">CLP</span>
                </span>
              </div>
              <div className="stat-card">
                <span className="stat-label">Cantidad de gastos</span>
                <span className="stat-figure" id="statCount">{ready ? expenses.length : "—"}</span>
              </div>
              <div className="stat-card">
                <span className="stat-label">Débito</span>
                <span className="stat-figure" id="statDebit">{ready ? fmtCLP(summary?.by_payment_method?.debito) : "—"}</span>
              </div>
              <div className="stat-card">
                <span className="stat-label">Crédito</span>
                <span className="stat-figure" id="statCredit">{ready ? fmtCLP(summary?.by_payment_method?.credito) : "—"}</span>
              </div>
              {ready && budgetItems.length > 0 && (
                <div className="stat-card">
                  <span className="stat-label">Libre en presupuestos</span>
                  <span className="stat-figure" id="statFree">{fmtCLP(freeBudget)}</span>
                </div>
              )}
            </div>
          </MetalFx>
          <p id="monthComparison" className="comparison" hidden={!prev?.total}>
            {prev?.total
              ? `${prev.diff >= 0 ? "+" : ""}${fmtCLP(prev.diff)} · ${prev.pct >= 0 ? "+" : ""}${Math.round(prev.pct * 100)}% vs ${prev.month}`
              : ""}
          </p>
          <p id="monthProjection" className="comparison" hidden={!ready || !isCurrentMonth}>
            {`Proyección al cierre: ${fmtCLP(projected)} · ritmo ${fmtCLP(dailyPace)}/día · quedan ${daysInMonth - elapsedDays} días${pendingRecurring ? ` · recurrentes pendientes ${fmtCLP(pendingRecurring)}` : ""}${dailyFree ? ` · libre hoy ${fmtCLP(dailyFree)}/día` : ""}`}
          </p>
          <button type="button" id="copySummary" className="text-action" onClick={copySummary}>
            Copiar resumen del mes
          </button>
          <h3 className="panel-title section-subtitle">Últimos 6 meses</h3>
          <TrendChart trend={trend} />
          <div className="export-bar" role="group" aria-label="Exportar a Excel">
            <span className="export-label">Exportar Excel (.xlsx)</span>
            <div className="export-actions">
              {["mensual", "trimestral", "anual", "todo"].map((p) => (
                <button key={p} type="button" className="btn btn--ghost" disabled={busy === p} onClick={() => exportExcel(p)}>
                  {p === "todo" ? "Todo" : p[0].toUpperCase() + p.slice(1)}
                </button>
              ))}
            </div>
          </div>
          <div className="export-bar" role="group" aria-label="Respaldo">
            <span className="export-label">Respaldo de datos</span>
            <div className="export-actions export-actions--two">
              <button type="button" className="btn btn--ghost" id="backupDownload" disabled={busy === "backup"} onClick={downloadBackup}>
                Descargar
              </button>
              <button type="button" className="btn btn--ghost" id="backupRestore" disabled={busy === "backup"} onClick={() => fileRef.current?.click()}>
                Restaurar
              </button>
            </div>
            <input
              type="file"
              id="backupFile"
              accept="application/json,.json"
              hidden
              ref={fileRef}
              onChange={(e) => {
                restoreBackup(e.target.files[0]);
                e.target.value = "";
              }}
            />
          </div>
          <div id="totalEmpty" className="empty" hidden={!ready || expenses.length > 0}>
            {expenses.length ? "" : `Nada registrado en ${monthName(currentMonth)}.`}
          </div>
          <h3 className="panel-title section-subtitle" id="movementsTitle" hidden={!expenses.length}>
            {movQ ? `Movimientos (${visibleExpenses.length})` : "Movimientos"}
          </h3>
          {expenses.length > 0 && (
            <div className="mov-toolbar">
              <input
                type="search" id="expenseSearch" className="mov-search" placeholder="Buscar nota o categoría"
                aria-label="Buscar en movimientos" value={movQ} onChange={(e) => setMovQ(e.target.value)}
              />
              <select id="expenseSort" className="mov-sort" aria-label="Ordenar movimientos" value={movSort} onChange={(e) => setMovSort(e.target.value)}>
                <option value="fecha">Fecha</option>
                <option value="monto">Monto</option>
              </select>
            </div>
          )}
          <ul id="expenseList" className="expense-list">
            {visibleExpenses.map((e) => (
              <li className="expense-row" key={`${e.id}-${e.date}`}>
                <div className="expense-main">
                  <span className="expense-note">{e.note || "—"}</span>
                  <div className="expense-meta">
                    <span className="expense-date">{e.date}</span>
                    <span className="expense-category">{e.category}</span>
                    <span className={`expense-keycap${e.payment_method === "credito" ? " expense-keycap--credito" : ""}`}>
                      {chip(e.payment_method)}
                    </span>
                  </div>
                </div>
                <span className="expense-amount">{fmtCLP(e.amount)}</span>
                <button className="btn btn--edit" aria-label="Editar gasto" onClick={() => setEdit({ type: "expense", item: e })}>
                  <IconEdit />
                </button>
                <button className="btn btn--delete" aria-label="Eliminar gasto" onClick={() => deleteExpense(e)}>
                  <IconX />
                </button>
              </li>
            ))}
          </ul>
          {movQ && visibleExpenses.length === 0 && (
            <p className="empty">Sin coincidencias para “{movQ}”. Prueba con otra nota o categoría.</p>
          )}
        </section>
      </main>

      {/* ---------- toast ---------- */}
      <div id="toast" className="toast" hidden={!toast} role="alert">
        {toast?.msg}
        {toast?.action && (
          <button type="button" className="toast-action" onClick={() => { clearTimeout(toastTimer.current); setToast(null); toast.action(); }}>
            Deshacer
          </button>
        )}
      </div>

      {/* ---------- diálogo editar ---------- */}
      <dialog id="editDialog" className="modal" ref={editRef} onClose={() => setEdit(null)}>
        <form id="editForm" method="dialog" noValidate onSubmit={saveEdit}>
          <div className="modal-header">
            <h2 id="editTitle">{!edit ? "Editar" : edit.type === "recurring" ? "Editar recurrente" : "Editar gasto"}</h2>
            <button type="button" className="btn btn--delete" aria-label="Cerrar" onClick={() => editRef.current?.close()}>
              <IconX />
            </button>
          </div>
          <div id="editFields">
          {edit && edit.type === "expense" && (
            <>
              <div className="field">
                <label>Fecha</label>
                <input type="date" name="date" defaultValue={edit.item.date} required />
              </div>
              <div className="field">
                <label>Nota</label>
                <input type="text" name="note" defaultValue={edit.item.note || ""} />
              </div>
            </>
          )}
          {edit && edit.type === "recurring" && (
            <div className="field">
              <label>Nombre</label>
              <input type="text" name="name" defaultValue={edit.item.name} required />
            </div>
          )}
          {edit && (
            <>
              <div className="field">
                <label>Monto (CLP)</label>
                <input type="text" name="amount" inputMode="numeric" defaultValue={fmtCLPNumber(edit.item.amount)} required />
              </div>
              <div className="field">
                <label>Categoría</label>
                <select name="category" defaultValue={edit.item.category}>
                  {categories.map((c) => (
                    <option key={c.id}>{c.name}</option>
                  ))}
                </select>
              </div>
              <div className="field">
                <label>Pago con</label>
                <select name="payment_method" defaultValue={edit.item.payment_method}>
                  <option value="debito">Débito</option>
                  <option value="credito">Crédito</option>
                </select>
              </div>
            </>
          )}
          {edit?.type === "recurring" && (
            <div className="field">
              <label>Frecuencia</label>
              <select name="frequency" defaultValue={edit.item.frequency}>
                {["Mensual", "Trimestral", "Anual"].map((y) => (
                  <option key={y}>{y}</option>
                ))}
              </select>
            </div>
          )}
          </div>
          <div className="modal-actions">
            <button type="button" className="btn btn--ghost" onClick={() => editRef.current?.close()}>
              Cancelar
            </button>
            <button type="submit" className="btn btn--primary">
              Guardar cambios
            </button>
          </div>
        </form>
      </dialog>

      {/* ---------- diálogo presupuestos ---------- */}
      <dialog id="budgetDialog" className="modal" ref={budgetRef} onClose={() => setBudgetValues(null)}>
        <form id="budgetForm" method="dialog" noValidate onSubmit={saveBudgets}>
          <div className="modal-header">
            <h2>Presupuesto del mes</h2>
            <button type="button" className="btn btn--delete" aria-label="Cerrar" onClick={() => budgetRef.current?.close()}>
              <IconX />
            </button>
          </div>
          <div id="budgetFields">
            {budgetValues &&
              categories.map((c) => (
                <div className="field" key={c.id}>
                  <label>{c.name}</label>
                  <input
                    name={c.name}
                    inputmode="numeric"
                    defaultValue={budgetValues[c.name] ? fmtCLPNumber(budgetValues[c.name]) : ""}
                    placeholder="Sin presupuesto"
                    onChange={formatMoneyInput}
                  />
                </div>
              ))}
          </div>
          <div className="modal-actions">
            <button type="button" className="btn btn--ghost" onClick={() => budgetRef.current?.close()}>
              Cancelar
            </button>
            <button type="submit" className="btn btn--primary">
              Guardar
            </button>
          </div>
        </form>
      </dialog>

      {/* ---------- diálogo categorías ---------- */}
      <dialog id="categoryDialog" className="modal" ref={catRef} onClose={() => setCatOpen(false)}>
        <div className="modal-header">
          <h2>Gestionar categorías</h2>
          <button type="button" className="btn btn--delete" aria-label="Cerrar" onClick={() => catRef.current?.close()}>
            <IconX />
          </button>
        </div>
        <form id="categoryForm" className="inline-form" onSubmit={addCategory}>
          <input id="newCategory" placeholder="Nueva categoría" />
          <button className="btn btn--primary" type="submit">
            Agregar
          </button>
        </form>
        <ul id="categoryManager" className="category-manager">
          {categories.map((c) => (
            <li key={c.id}>
              <span>{c.name}</span>
              <span>
                <button className="text-action" onClick={() => renameCategory(c)}>
                  Renombrar
                </button>
                <button className="text-action" onClick={() => removeCategory(c)}>
                  Eliminar
                </button>
              </span>
            </li>
          ))}
        </ul>
      </dialog>

      {/* ---------- diálogo de confirmación (en la app, no del navegador) ---------- */}
      <dialog id="confirmDialog" className="modal" ref={askRef} onClose={() => setAsk(null)}>
        {ask && (
          <>
            <div className="modal-header">
              <h2>Confirmar</h2>
              <button type="button" className="btn btn--delete" aria-label="Cerrar" onClick={() => askRef.current?.close()}>
                <IconX />
              </button>
            </div>
            <p className="modal-message">{ask.message}</p>
            <div className="modal-actions">
              <button type="button" className="btn btn--ghost" onClick={() => askRef.current?.close()}>
                Cancelar
              </button>
              <button
                type="button"
                className="btn btn--primary"
                onClick={async () => {
                  const fn = ask.onConfirm;
                  askRef.current?.close();
                  await fn?.();
                }}
              >
                {ask.confirmLabel}
              </button>
            </div>
          </>
        )}
      </dialog>

      {/* ---------- diálogo renombrar categoría ---------- */}
      <dialog id="renameDialog" className="modal" ref={promptRef} onClose={() => setPromptCat(null)}>
        <form id="renameForm" method="dialog" noValidate onSubmit={saveRename}>
          <div className="modal-header">
            <h2>Renombrar categoría</h2>
            <button type="button" className="btn btn--delete" aria-label="Cerrar" onClick={() => promptRef.current?.close()}>
              <IconX />
            </button>
          </div>
          <div className="field">
            <label htmlFor="renameCategoryInput">Nuevo nombre</label>
            <input
              id="renameCategoryInput"
              name="renameCategory"
              type="text"
              value={promptValue}
              aria-invalid={!!promptError}
              aria-describedby={promptError ? "renameError" : undefined}
              onChange={(e) => { setPromptValue(e.target.value); if (promptError) setPromptError(""); }}
            />
            {promptError && <p className="field-error" id="renameError" role="alert">{promptError}</p>}
          </div>
          <div className="modal-actions">
            <button type="button" className="btn btn--ghost" onClick={() => promptRef.current?.close()}>
              Cancelar
            </button>
            <button type="submit" className="btn btn--primary">
              Guardar
            </button>
          </div>
        </form>
      </dialog>
    </>
  );
}
