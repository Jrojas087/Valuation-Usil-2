# app.py — ValuationSuite USIL v2.0
# Dashboard DCF · Monte Carlo · Análisis de Sensibilidad
# Monedas: PYG (Guaraní) y USD (Dólar) · Export PDF/TXT · MBA Proyectos de Inversión

import io
from datetime import date
from importlib import reload
from threading import Lock

import numpy as np
import numpy_financial as npf
import plotly.graph_objects as go
import streamlit as st

# ─────────────────────────────────────────────────────────────────────────────
# Page config
# ─────────────────────────────────────────────────────────────────────────────
st.set_page_config(
    page_title="ValuationSuite USIL — Evaluación Financiera",
    layout="wide",
    initial_sidebar_state="expanded",
)


@st.cache_resource(show_spinner=False)
def report_import_lock():
    return Lock()


with report_import_lock():
    import report_usil as rep

    # Streamlit puede conservar el módulo anterior durante una actualización en caliente.
    required_report_fields = {"dep_y1", "irr_includes_terminal"}
    if not required_report_fields.issubset(rep.OnePager.__dataclass_fields__):
        rep = reload(rep)

# ─────────────────────────────────────────────────────────────────────────────
# CSS premium dark — métricas compactas
# ─────────────────────────────────────────────────────────────────────────────
st.markdown("""
<style>
:root {
  --bg0:#050914; --bg1:#071026; --card:#0b1733; --card2:#0d1b3d;
  --line:rgba(255,255,255,.08); --text:#eaf1ff; --muted:rgba(234,241,255,.72);
  --accent:#66a9ff; --good:#27d17c; --warn:#ffcc66; --bad:#ff5d5d;
}
html, body, [class*="stApp"] {
  background: radial-gradient(1200px 700px at 20% 0%, #0a1736 0%, var(--bg0) 55%, #04070f 100%) !important;
  color: var(--text) !important;
}
h1,h2,h3,h4,h5,h6,p,div,span,label { color: var(--text); }
[data-testid="stSidebar"] {
  background: linear-gradient(180deg, var(--bg1), #050914) !important;
  border-right: 1px solid var(--line);
}
[data-testid="stMetric"] {
  background: linear-gradient(180deg, rgba(255,255,255,.05), rgba(255,255,255,.02));
  border: 1px solid var(--line); padding: 10px 12px; border-radius: 12px;
}
/* Tamaño compacto para valores de métricas */
[data-testid="stMetricValue"] { font-size: 1.05rem !important; line-height: 1.3 !important; }
[data-testid="stMetricLabel"] { font-size: .78rem !important; }
[data-testid="stMetricDelta"] { font-size: .76rem !important; }
.block-container { padding-top: 1rem; padding-bottom: 1rem; }
hr { border-color: var(--line); }
.card {
  background: linear-gradient(180deg, rgba(255,255,255,.05), rgba(255,255,255,.02));
  border: 1px solid var(--line); border-radius: 16px; padding: 14px 16px;
  box-shadow: 0 8px 24px rgba(0,0,0,.22);
}
.card h3 { margin: 0 0 6px 0; font-size: .98rem; }
.small { color: var(--muted); font-size: .82rem; }
.pill {
  display:inline-block; padding: 5px 12px; border-radius: 999px;
  border: 1px solid var(--line); background: rgba(102,169,255,.10);
  font-weight: 700; letter-spacing: .02em;
}
.pill.good { background: rgba(39,209,124,.14); }
.pill.warn { background: rgba(255,204,102,.14); }
.pill.bad  { background: rgba(255,93,93,.14); }
</style>
""", unsafe_allow_html=True)

# ─────────────────────────────────────────────────────────────────────────────
# Selección de moneda (PYG / USD)
# ─────────────────────────────────────────────────────────────────────────────
_CURR_OPTIONS = {
    "PYG 🇵🇾  Guaraní Paraguayo": ("Gs.", 0),
    "USD 🇺🇸  Dólar Estadounidense": ("$", 2),
}
_curr_sel  = st.sidebar.selectbox("💱 Moneda del proyecto", list(_CURR_OPTIONS.keys()), index=0)
_sym, _dec = _CURR_OPTIONS[_curr_sel]
CURRENCY   = _curr_sel.split()[0]
_money_fmt = "%.0f" if _dec == 0 else "%.2f"   # Gs. no usa centavos; USD sí

def _money_hint(x) -> None:
    """Muestra el valor con separador de miles debajo del input (number_input no lo soporta nativamente)."""
    st.sidebar.caption(f"= {fmt_money(x)}")

_IS_PYG = (CURRENCY == "PYG")
_DEF = {
    "capex0":   3_500_000_000.0  if _IS_PYG else 1_000_000.0,
    "step_big": 50_000_000.0     if _IS_PYG else 50_000.0,
    "step_med": 100_000_000.0    if _IS_PYG else 100_000.0,
    "step_sm":  25_000_000.0     if _IS_PYG else 25_000.0,
    "step_wc":  10_000_000.0     if _IS_PYG else 10_000.0,
    "debt":     2_000_000_000.0  if _IS_PYG else 600_000.0,
    "equity":   3_000_000_000.0  if _IS_PYG else 900_000.0,
    "sales":    10_000_000_000.0 if _IS_PYG else 3_000_000.0,
    "cvar":     6_000_000_000.0  if _IS_PYG else 1_800_000.0,
    "cfix":     2_750_000_000.0  if _IS_PYG else 825_000.0,
    "dep":      1_500_000_000.0  if _IS_PYG else 450_000.0,
    "capex_y1": 250_000_000.0    if _IS_PYG else 75_000.0,
    "d_ar":     90_000_000.0     if _IS_PYG else 27_000.0,
    "d_inv":    80_000_000.0     if _IS_PYG else 24_000.0,
    "d_ap":     30_000_000.0     if _IS_PYG else 9_000.0,
}

# ─────────────────────────────────────────────────────────────────────────────
# Formateadores
# ─────────────────────────────────────────────────────────────────────────────
def fmt_money(x) -> str:
    """Formato completo con todos los dígitos."""
    try:
        v = float(x)
        if not np.isfinite(v):
            return "—"
    except Exception:
        return "—"
    if _dec == 0:
        return f"{_sym} " + f"{v:,.0f}".replace(",", ".")
    return f"{_sym} {v:,.{_dec}f}"

def fmt_money_short(x) -> str:
    """Formato para tarjetas KPI. PYG: unidades completas. USD: abreviado."""
    try:
        v = float(x)
        if not np.isfinite(v):
            return "—"
    except Exception:
        return "—"
    if _IS_PYG:
        return fmt_money(v)
    sign = "−" if v < 0 else ""
    av = abs(v)
    if av >= 1_000_000:
        return f"{sign}{_sym} {av/1_000_000:.2f}M"
    if av >= 1_000:
        return f"{sign}{_sym} {av/1_000:.1f}K"
    return f"{sign}{fmt_money(av)}"

def fmt_pct(x) -> str:
    try:
        v = float(x)
        if not np.isfinite(v):
            return "—"
        return f"{v * 100:.2f}%"
    except Exception:
        return "—"

# ─────────────────────────────────────────────────────────────────────────────
# Utilidades de cálculo
# ─────────────────────────────────────────────────────────────────────────────
MIN_SPREAD = 0.005
MC_SIMS = 15_000

def safe_irr(cashflows):
    try:
        irr = float(npf.irr(cashflows))
    except Exception:
        return None
    return irr if np.isfinite(irr) and irr > -1.0 else None


def valid_discount_rate(wacc: float) -> bool:
    return np.isfinite(wacc) and wacc > -1.0


def calculate_dcf(capex0: float, fcfs: np.ndarray, years: np.ndarray, wacc: float, g_inf: float):
    unavailable = (float("nan"),) * 4
    if not (valid_discount_rate(wacc) and wacc > g_inf + MIN_SPREAD):
        return unavailable

    with np.errstate(over="ignore", invalid="ignore", divide="ignore"):
        discount_factors = (1 + wacc) ** years
        terminal_value = float(fcfs[-1] * (1 + g_inf) / (wacc - g_inf))
        pv_fcf = float(np.sum(fcfs / discount_factors))
        pv_tv = float(terminal_value / discount_factors[-1])
        npv = pv_fcf + pv_tv - capex0
    result = terminal_value, pv_fcf, pv_tv, npv
    return result if np.isfinite(result).all() else unavailable

def payback_simple(capex0: float, fcfs: np.ndarray):
    cum = -capex0
    for i, f in enumerate(fcfs, 1):
        prev = cum
        cum += f
        if cum >= 0:
            frac = (0 - prev) / f if f != 0 else 0.0
            return float(i - 1 + frac)
    return None

def payback_discounted(capex0: float, fcfs: np.ndarray, wacc: float):
    cum = -capex0
    for i, f in enumerate(fcfs, 1):
        pv = f / (1 + wacc) ** i
        prev = cum
        cum += pv
        if cum >= 0:
            frac = (0 - prev) / pv if pv != 0 else 0.0
            return float(i - 1 + frac)
    return None

# ─────────────────────────────────────────────────────────────────────────────
# Monte Carlo con variaciones predefinidas alrededor del caso base
# ─────────────────────────────────────────────────────────────────────────────
@st.cache_data(show_spinner=False, max_entries=32)
def run_monte_carlo(sims, fcf_y1, n_years, g_exp, g_inf, wacc, capex0):
    # La semilla fija permite repetir un mismo ejemplo en clase.
    rng = np.random.default_rng(42)
    growth = g_exp + rng.triangular(-0.03, 0.0, 0.03, sims)
    rates = wacc + rng.triangular(-0.02, 0.0, 0.02, sims)
    initial_capex = capex0 * rng.triangular(0.90, 1.0, 1.10, sims)
    first_fcf = fcf_y1 * rng.triangular(0.85, 1.0, 1.15, sims)
    valid = (growth >= -1.0) & (rates > -1.0) & (rates > g_inf + MIN_SPREAD)
    years = np.arange(1, n_years + 1)
    rates = rates[valid]
    with np.errstate(over="ignore", invalid="ignore", divide="ignore"):
        flows = first_fcf[valid, None] * (1.0 + growth[valid, None]) ** (years - 1)
        flows[:, -1] += flows[:, -1] * (1.0 + g_inf) / (rates - g_inf)
        simulated_npv = np.sum(flows / (1.0 + rates[:, None]) ** years, axis=1) - initial_capex[valid]
    return simulated_npv[np.isfinite(simulated_npv)]

# ─────────────────────────────────────────────────────────────────────────────
# Sidebar — Inputs con tooltips explicativos (hover)
# ─────────────────────────────────────────────────────────────────────────────
with st.sidebar.expander("ℹ️ ¿Cómo usar esta aplicación?", expanded=False):
    st.markdown("""
**Pasos:**
1. Seleccioná la **moneda** (PYG o USD)
2. Completá los datos en cada sección del sidebar
3. Los resultados se actualizan en tiempo real
4. Pasá el mouse sobre el ícono **ℹ️** de cada indicador para ver su explicación
5. Descargá el reporte en TXT o PDF al final
""")

st.sidebar.divider()
st.sidebar.header("🧩 Identificación")
programa    = st.sidebar.text_input("Programa", "MBA USIL")
project     = st.sidebar.text_input("Proyecto", "Proyecto ABC")
responsible = st.sidebar.text_input("Responsable", "Docente: Jorge Rojas")
integrantes = st.sidebar.text_area("Integrantes", "",
    help="Nombres de los integrantes del equipo (se imprimirán en el PDF).")

st.sidebar.divider()
st.sidebar.header("0) Inversión inicial")
capex0 = st.sidebar.number_input(
    f"CAPEX Año 0 ({CURRENCY})",
    value=_DEF["capex0"], step=_DEF["step_big"], min_value=1.0, format=_money_fmt,
    help="Monto total invertido para arrancar el proyecto: maquinaria, obra civil, licencias, capital inicial, etc."
)
_money_hint(capex0)

st.sidebar.divider()
st.sidebar.header("1) CAPM / WACC")
rf = st.sidebar.number_input("Rf (%)", value=4.5, step=0.1,
    help="Tasa libre de riesgo: rendimiento de un bono del gobierno sin riesgo de default (ej. Bono del Tesoro EE.UU. a 10 años). Referencia global: 4–5%.") / 100
erp = st.sidebar.number_input("ERP (%)", value=5.5, step=0.1,
    help="Prima de riesgo del mercado: retorno adicional que da el mercado accionario sobre la tasa libre de riesgo. Histórico EE.UU.: 5–6%.") / 100
crp = st.sidebar.number_input("CRP (%)", value=2.0, step=0.1,
    help="Prima de riesgo país: compensación adicional por invertir en un país emergente. Paraguay ≈ 2%. Consultá Damodaran.com para valores actualizados.") / 100
beta_u = st.sidebar.number_input("βU (desapalancada)", value=0.90, step=0.05,
    help="Beta desapalancada: mide el riesgo del negocio sin el efecto de la deuda. β=1 = mismo riesgo que el mercado. β<1 = menos riesgoso. Consultá betas por sector en Damodaran.com.")
tax_rate = st.sidebar.number_input("Impuesto T (%)", value=10.0, step=0.5,
    help="Tasa del Impuesto a la Renta Empresarial (IRE) en Paraguay. El ejemplo usa 10 %.") / 100

st.sidebar.divider()
st.sidebar.header("2) Estructura de capital")
debt = st.sidebar.number_input(f"Deuda (D) [{CURRENCY}]", value=_DEF["debt"], step=_DEF["step_big"], min_value=0.0, format=_money_fmt,
    help="Deuda financiera total del proyecto (préstamos bancarios, bonos, etc.).")
_money_hint(debt)
equity_bk = st.sidebar.number_input(f"Capital propio (E) [{CURRENCY}]", value=_DEF["equity"], step=_DEF["step_big"], min_value=1.0, format=_money_fmt,
    help="Aporte de los socios/accionistas. E + D = inversión total financiada.")
_money_hint(equity_bk)
kd = st.sidebar.number_input("Kd (%)", value=7.0, step=0.25,
    help="Costo de la deuda: tasa de interés anual del préstamo antes de impuestos. El modelo la ajusta por el beneficio fiscal (× (1−T)).") / 100

st.sidebar.divider()
st.sidebar.header("3A) Contable Año 1 → FCF₁")
sales_y1 = st.sidebar.number_input(f"Ventas Año 1 [{CURRENCY}]", value=_DEF["sales"], step=_DEF["step_med"], min_value=0.0, format=_money_fmt,
    help="Ingresos totales proyectados para el primer año de operación.")
_money_hint(sales_y1)
cvar_y1 = st.sidebar.number_input(f"Costos variables [{CURRENCY}]", value=_DEF["cvar"], step=_DEF["step_med"], min_value=0.0, format=_money_fmt,
    help="Costos que varían con el volumen de ventas: materia prima, comisiones, transporte, etc.")
_money_hint(cvar_y1)
cfix_y1 = st.sidebar.number_input(f"Costos fijos [{CURRENCY}]", value=_DEF["cfix"], step=_DEF["step_big"], min_value=0.0, format=_money_fmt,
    help="Costos que no cambian con el volumen: alquileres, sueldos administrativos, seguros, etc.")
_money_hint(cfix_y1)
dep_y1 = st.sidebar.number_input(f"Depreciación (no caja) [{CURRENCY}]", value=_DEF["dep"], step=_DEF["step_big"], min_value=0.0, format=_money_fmt,
    help="Depreciación anual de activos fijos. Es un gasto contable que NO implica salida de caja, por eso se suma de vuelta al calcular el FCF.")
_money_hint(dep_y1)
capex_y1 = st.sidebar.number_input(f"CAPEX Año 1 (mant.) [{CURRENCY}]", value=_DEF["capex_y1"], step=_DEF["step_sm"], min_value=0.0, format=_money_fmt,
    help="Inversiones de mantenimiento y crecimiento del Año 1 (reposición de equipos, expansiones). SÍ implica salida de caja.")
_money_hint(capex_y1)
st.sidebar.markdown("**Δ Capital de trabajo**")
d_ar  = st.sidebar.number_input(f"Δ AR (cuentas cobrar) [{CURRENCY}]", value=_DEF["d_ar"], step=_DEF["step_wc"], format=_money_fmt,
    help="Aumento en cuentas por cobrar: dinero que te deben los clientes. Un aumento reduce el FCF (dinero inmovilizado).")
_money_hint(d_ar)
d_inv = st.sidebar.number_input(f"Δ INV (inventarios) [{CURRENCY}]",   value=_DEF["d_inv"], step=_DEF["step_wc"], format=_money_fmt,
    help="Aumento en inventarios. Un aumento reduce el FCF (inversión en stock).")
_money_hint(d_inv)
d_ap  = st.sidebar.number_input(f"Δ AP (cuentas pagar) [{CURRENCY}]",  value=_DEF["d_ap"],  step=_DEF["step_wc"], format=_money_fmt,
    help="Aumento en cuentas por pagar: lo que le debés a proveedores. Un aumento MEJORA el FCF (financiamiento gratuito de corto plazo).")
_money_hint(d_ap)

st.sidebar.divider()
st.sidebar.header("3B) Proyección + perpetuidad")
n_years = int(st.sidebar.slider("Años de proyección (N)", 3, 10, 5,
    help="Horizonte explícito de proyección. Más allá de este período se asume una perpetuidad (Valor Terminal)."))
g_exp = st.sidebar.number_input("g explícito (%) ciclo 1..N", value=5.0, step=0.25,
    help="Tasa de crecimiento anual de los FCF durante los N años proyectados. Basarse en proyecciones de ventas y el sector.") / 100
g_inf = st.sidebar.number_input("g perpetuidad (%)", value=2.0, step=0.10,
    help="Tasa de crecimiento a largo plazo (para siempre). Generalmente igual o menor a la inflación esperada del país. DEBE ser menor que el WACC.") / 100

# ─────────────────────────────────────────────────────────────────────────────
# Cálculos determinísticos
# ─────────────────────────────────────────────────────────────────────────────
D, E = float(debt), float(equity_bk)
V    = max(D + E, 1e-9)
wD, wE = D / V, E / V

beta_l = beta_u * (1 + (1 - tax_rate) * (D / max(E, 1e-9)))
ke     = rf + beta_l * erp + crp
wacc   = wE * ke + wD * kd * (1 - tax_rate)

ebit        = sales_y1 - cvar_y1 - cfix_y1 - dep_y1
nopat       = ebit * (1 - tax_rate)
delta_wc    = d_ar + d_inv - d_ap
fcf_y1_calc = nopat + dep_y1 - capex_y1 - delta_wc

years      = np.arange(1, n_years + 1)
fcf_series = fcf_y1_calc * (1 + g_exp) ** (years - 1)

tv, pv_fcf, pv_tv, npv_base = calculate_dcf(capex0, fcf_series, years, wacc, g_inf)
valid_tv = np.isfinite(npv_base)

cashflows = [-capex0] + list(fcf_series)
if valid_tv:
    cashflows[-1] += tv
irr_base   = safe_irr(cashflows)
irr_spread = irr_base - wacc if valid_tv and irr_base is not None else None

pb_simple = payback_simple(capex0, fcf_series)
pb_disc   = payback_discounted(capex0, fcf_series, wacc) if valid_discount_rate(wacc) else None

# ─────────────────────────────────────────────────────────────────────────────
# Lectura del caso base
# ─────────────────────────────────────────────────────────────────────────────
if not np.isfinite(npv_base):
    verdict   = "OBSERVADO"
    checks    = [("VAN base calculable", False)]
    rationale = "Revisá los supuestos para obtener un VAN base válido."
elif npv_base > 0:
    verdict   = "FAVORABLE"
    checks    = [("VAN base > 0", True)]
    rationale = "Con los supuestos del caso base, el proyecto genera valor al descontar sus flujos al WACC."
else:
    verdict   = "NO FAVORABLE"
    checks    = [("VAN base > 0", False)]
    rationale = "Con los supuestos del caso base, el VAN es cero o negativo. Revisá los supuestos del proyecto."

# ─────────────────────────────────────────────────────────────────────────────
# Advertencias de validación
# ─────────────────────────────────────────────────────────────────────────────
if (cvar_y1 + cfix_y1) > sales_y1:
    st.warning("⚠️ Costos operativos (variables + fijos) superan las ventas Año 1. EBIT será negativo.")
if fcf_y1_calc < 0:
    st.warning(f"⚠️ FCF Año 1 calculado es negativo ({fmt_money(fcf_y1_calc)}). Verificar el bridge contable.")
if not valid_discount_rate(wacc):
    st.error("⛔ El WACC debe ser superior a −100 % para descontar los flujos.")
elif wacc <= g_inf + MIN_SPREAD:
    st.error(f"⛔ WACC ({fmt_pct(wacc)}) no supera g∞ + spread ({fmt_pct(g_inf + MIN_SPREAD)}). Valor terminal inválido.")
elif not valid_tv:
    st.error("⛔ No se pudo calcular el VAN y el valor terminal con los supuestos ingresados.")
if irr_spread is not None and irr_spread < 0:
    st.warning(f"⚠️ La TIR del caso base ({fmt_pct(irr_base)}) está por debajo del WACC ({fmt_pct(wacc)}).")

# ─────────────────────────────────────────────────────────────────────────────
# Header del dashboard
# ─────────────────────────────────────────────────────────────────────────────
st.title("📊 ValuationSuite USIL — One-Pager Ejecutivo")
st.caption(f"DCF · Sensibilidad · Moneda: {CURRENCY} · Pasá el mouse sobre ℹ️ para ver explicaciones")

hL, hR = st.columns([0.78, 0.22], gap="large")
with hL:
    st.markdown(f"""
    <div class="card">
      <div style="display:flex;justify-content:space-between;align-items:flex-end;gap:14px;">
        <div>
          <div style="font-size:.98rem;font-weight:800;letter-spacing:.02em;">
            ONE-PAGER EJECUTIVO — EVALUACIÓN FINANCIERA ({CURRENCY})
          </div>
          <div class="small">Universidad San Ignacio de Loyola (USIL) — MBA — Proyectos de Inversión / Valuation</div>
          <div class="small">Proyecto: <b>{project}</b> &nbsp;|&nbsp; Responsable: <b>{responsible}</b></div>
        </div>
        <div class="small" style="text-align:right;white-space:nowrap;">Fecha: <b>{date.today().isoformat()}</b></div>
      </div>
    </div>
    """, unsafe_allow_html=True)
with hR:
    pill_cls = {"FAVORABLE": "good", "NO FAVORABLE": "bad", "OBSERVADO": "warn"}[verdict]
    st.markdown(f"""
    <div class="card" style="text-align:center;">
      <div class="small">Lectura del caso base</div>
      <div class="pill {pill_cls}" style="font-size:1rem;">{verdict}</div>
    </div>
    """, unsafe_allow_html=True)

st.markdown("")

# ─────────────────────────────────────────────────────────────────────────────
# KPIs del caso base
# ─────────────────────────────────────────────────────────────────────────────
r1c1, r1c2, r1c3, r1c4 = st.columns(4, gap="medium")
r1c1.metric("VAN (base)", fmt_money_short(npv_base) if np.isfinite(npv_base) else "—", "Determinístico",
    help="Valor Actual Neto: mide si el proyecto crea o destruye valor. VAN > 0 = rentable ✅ | VAN < 0 = destruye valor ❌. Es la métrica más importante. Fórmula: suma de FCF descontados al WACC + Valor Terminal − Inversión Inicial.")
r1c2.metric(
    "TIR (base)" if valid_tv else "TIR (años proyectados)",
    fmt_pct(irr_base) if irr_base is not None else "N/A",
    "Con valor terminal" if valid_tv else "Sin valor terminal",
    delta_color="off",
    help="Tasa que lleva a cero el VAN de los flujos incluidos en este cálculo.",
)
r1c3.metric("TIR − WACC", fmt_pct(irr_spread) if irr_spread is not None else "N/A", "Spread sobre costo capital",
    help="Diferencia en puntos porcentuales entre la TIR del caso base y el WACC. Se muestra cuando la TIR incluye el valor terminal.")
r1c4.metric("WACC", fmt_pct(wacc), f"Ke {fmt_pct(ke)} · Kd {fmt_pct(kd)}",
    help="Costo Promedio Ponderado del Capital: tasa mínima de retorno que debe generar el proyecto para satisfacer a inversores y bancos. Combina Ke (costo del capital propio, calculado con CAPM) y Kd (costo de la deuda, ajustado por escudo fiscal).")

r2c1, r2c2 = st.columns(2, gap="medium")
r2c1.metric("Payback", f"{pb_simple:.1f} años" if pb_simple is not None else "N/A", "Simple",
    help="Período de recupero simple: años necesarios para recuperar la inversión inicial con los flujos de caja sin descontar. Más corto = mejor. Limitación: ignora el valor del dinero en el tiempo.")
r2c2.metric("Payback (desc.)", f"{pb_disc:.1f} años" if pb_disc is not None else "N/A", "Descontado al WACC",
    help="Período de recupero descontado: igual que el payback simple, pero descuenta los flujos al WACC antes de acumularlos. Más conservador y preciso: reconoce que el dinero futuro vale menos que el dinero hoy.")

st.markdown("")

# ─────────────────────────────────────────────────────────────────────────────
# Fila central: Decisión & supuestos  +  Value Bridge Waterfall
# ─────────────────────────────────────────────────────────────────────────────
colA, colB = st.columns([0.55, 0.45], gap="large")

with colA:
    st.markdown('<div class="card">', unsafe_allow_html=True)
    st.markdown("### 📋 Decisión & supuestos")
    st.write(rationale)
    st.markdown("**Supuestos clave**")
    st.markdown(
        f"- Horizonte: **{n_years} años** + perpetuidad &nbsp;·&nbsp; g: **{fmt_pct(g_exp)}** &nbsp;·&nbsp; g∞: **{fmt_pct(g_inf)}**\n"
        f"- WACC: **{fmt_pct(wacc)}** &nbsp;·&nbsp; Ke: **{fmt_pct(ke)}** &nbsp;·&nbsp; Kd: **{fmt_pct(kd)}** &nbsp;·&nbsp; T: **{fmt_pct(tax_rate)}**\n"
        f"- βU: **{beta_u:.2f}** → βL: **{beta_l:.2f}** &nbsp;·&nbsp; CAPEX₀: **{fmt_money_short(capex0)}**\n"
        f"- FCF₁ (calculado): **{fmt_money_short(fcf_y1_calc)}**"
    )
    st.markdown("**Puente contable → FCF₁**")
    st.markdown(
        f"EBIT: {fmt_money_short(ebit)} → NOPAT: {fmt_money_short(nopat)}\n"
        f"+ Dep: {fmt_money_short(dep_y1)} − CAPEX mant.: {fmt_money_short(capex_y1)} − ΔCT: {fmt_money_short(delta_wc)}"
    )
    if ebit < 0 and nopat > ebit:
        st.caption(
            f"Con EBIT negativo, el NOPAT supone que un ahorro fiscal de {fmt_money(nopat - ebit)} "
            "puede aprovecharse en el mismo ejercicio."
        )
    st.markdown("**Criterio de evaluación**")
    for label, ok in checks:
        st.write(("✅ " if ok else "❌ ") + label)
    st.markdown("</div>", unsafe_allow_html=True)

with colB:
    st.markdown('<div class="card">', unsafe_allow_html=True)
    st.markdown("### 🏗️ Estructura del valor (Waterfall)")
    if np.isfinite(npv_base):
        fig_wf = go.Figure(go.Waterfall(
            orientation="v",
            measure=["relative", "relative", "relative", "total"],
            x=["PV FCF\n(ciclo 1..N)", "PV TV\n(perpetuidad)", "− CAPEX₀\n(inversión)", "VAN\n(neto)"],
            y=[pv_fcf, pv_tv, -capex0, 0],
            connector={"line": {"color": "rgba(255,255,255,0.12)", "width": 1}},
            increasing={"marker": {"color": "#27d17c"}},
            decreasing={"marker": {"color": "#ff5d5d"}},
            totals={"marker": {"color": "#66a9ff"}},
            text=[fmt_money_short(pv_fcf), fmt_money_short(pv_tv),
                  fmt_money_short(-capex0), fmt_money_short(npv_base)],
            textposition="outside",
        ))
        fig_wf.update_layout(
            height=300,
            margin=dict(l=10, r=10, t=25, b=10),
            paper_bgcolor="rgba(0,0,0,0)",
            plot_bgcolor="rgba(0,0,0,0)",
            showlegend=False,
            font=dict(color="#eaf1ff", size=10),
        )
        fig_wf.update_yaxes(showgrid=True, gridcolor="rgba(255,255,255,.07)")
        st.plotly_chart(fig_wf, use_container_width=True, config={"displayModeBar": False})
        st.caption(f"VAN = **{fmt_money(npv_base)}**")
    else:
        st.warning("TV inválida: ajustar WACC y g∞.")
    st.markdown("</div>", unsafe_allow_html=True)

st.markdown("")

# ─────────────────────────────────────────────────────────────────────────────
# Flujos proyectados
# ─────────────────────────────────────────────────────────────────────────────
with st.container():
    st.markdown('<div class="card">', unsafe_allow_html=True)
    st.markdown("### 📈 Flujos de caja proyectados (FCF)")
    st.markdown(
        "<div class='small'>Verde = FCF positivo · Rojo = FCF negativo · Línea punteada: PV acumulado al WACC</div>",
        unsafe_allow_html=True,
    )
    bar_colors = ["#27d17c" if f >= 0 else "#ff5d5d" for f in fcf_series]
    with np.errstate(over="ignore", invalid="ignore", divide="ignore"):
        cum_pv = (np.cumsum(fcf_series / (1 + wacc) ** years)
                  if valid_discount_rate(wacc) else np.full(len(years), float("nan")))

    fig_fcf = go.Figure()
    fig_fcf.add_trace(go.Bar(
        x=[f"Año {i}" for i in years],
        y=fcf_series.tolist(),
        marker_color=bar_colors,
        name="FCF",
        yaxis="y",
    ))
    fig_fcf.add_trace(go.Scatter(
        x=[f"Año {i}" for i in years],
        y=cum_pv.tolist(),
        mode="lines+markers",
        name="PV acumulado",
        line=dict(color="#66a9ff", width=2, dash="dot"),
        marker=dict(size=5),
        yaxis="y2",
    ))
    fig_fcf.update_layout(
        height=280,
        margin=dict(l=10, r=10, t=10, b=10),
        paper_bgcolor="rgba(0,0,0,0)",
        plot_bgcolor="rgba(0,0,0,0)",
        legend=dict(x=0.02, y=0.98, bgcolor="rgba(0,0,0,0)", font=dict(color="#eaf1ff", size=9)),
        font=dict(color="#eaf1ff", size=10),
        yaxis=dict(showgrid=True, gridcolor="rgba(255,255,255,.07)"),
        yaxis2=dict(overlaying="y", side="right", showgrid=False),
    )
    st.plotly_chart(fig_fcf, use_container_width=True, config={"displayModeBar": False})
    if np.isfinite(tv):
        st.caption(f"TV (año {n_years}): {fmt_money_short(tv)} · PV(TV): {fmt_money_short(pv_tv)}")
    st.markdown("</div>", unsafe_allow_html=True)

st.markdown(
    "<div class='small' style='text-align:center;margin-top:6px;'>"
    "Uso académico (MBA). Resultados dependen de supuestos; no sustituyen due diligence. · ValuationSuite USIL v2.0</div>",
    unsafe_allow_html=True,
)

st.divider()

# ─────────────────────────────────────────────────────────────────────────────
# Análisis de Sensibilidad — WACC × g_exp
# ─────────────────────────────────────────────────────────────────────────────
st.header("🔍 Análisis de Sensibilidad — WACC × g")
st.caption("VAN recalculado variando WACC (filas) y g explícito (columnas). Verde = VAN > 0 · Rojo = VAN < 0 · Borde azul = caso base.")

with st.expander("ℹ️ ¿Cómo leer esta tabla?", expanded=False):
    st.markdown("""
**Filas = WACC** (costo de capital). Cada fila vuelve a descontar los flujos con la tasa indicada.

**Columnas = g** (crecimiento de los flujos). Cada columna proyecta los flujos con la tasa indicada.

- 🟢 **Verde**: proyecto rentable bajo esa combinación.
- 🔴 **Rojo**: proyecto no rentable bajo esa combinación.
- **Celda con borde azul** = tu caso base (valores actuales del sidebar).
- **—**: el VAN de esa combinación no puede calcularse.
- **Regla práctica**: si la mayoría de celdas son verdes, el proyecto es robusto.
""")

WACC_DELTAS  = [-0.030, -0.015, 0.000,  0.015,  0.030]
G_EXP_DELTAS = [-0.020, -0.010, 0.000,  0.010,  0.020]
wacc_labels  = [f"{(wacc + dw)*100:.1f}%" for dw in WACC_DELTAS]
g_exp_labels = [f"{(g_exp + dg)*100:.1f}%" for dg in G_EXP_DELTAS]
npv_ref      = abs(float(npv_base)) if np.isfinite(npv_base) and npv_base != 0 else 1.0

sens_rows = []
for dw in WACC_DELTAS:
    row = []
    for dg in G_EXP_DELTAS:
        w = wacc + dw
        g = g_exp + dg
        fs = fcf_y1_calc * (1 + g) ** (years - 1)
        _, _, _, sensitivity_npv = calculate_dcf(capex0, fs, years, w, g_inf)
        row.append(sensitivity_npv)
    sens_rows.append(row)

g_th = "".join(f'<th style="padding:5px 8px;text-align:right;color:#66a9ff;font-size:.8rem;">{lbl}</th>' for lbl in g_exp_labels)
tbody = ""
for ri, (wacc_lbl, row_data) in enumerate(zip(wacc_labels, sens_rows)):
    is_base_row = (ri == 2)
    row_bg = "background:rgba(102,169,255,0.06);" if is_base_row else ""
    tbody += f'<tr style="{row_bg}">'
    tbody += f'<td style="padding:5px 8px;color:#eaf1ff;font-size:.8rem;font-weight:{"700" if is_base_row else "400"};">{wacc_lbl}</td>'
    for ci, val in enumerate(row_data):
        is_base_cell = (ri == 2 and ci == 2)
        base_border  = "border:2px solid #66a9ff;" if is_base_cell else ""
        if not np.isfinite(val):
            cs, ct = "background:rgba(255,255,255,0.04);color:#555;", "—"
        elif val > 0:
            alpha = 0.10 + min(val / (npv_ref * 3 + 1), 1.0) * 0.35
            cs = f"background:rgba(39,209,124,{alpha:.2f});color:#27d17c;font-weight:700;"
            ct = fmt_money_short(val)
        else:
            alpha = 0.10 + min(abs(val) / (npv_ref * 3 + 1), 1.0) * 0.35
            cs = f"background:rgba(255,93,93,{alpha:.2f});color:#ff5d5d;font-weight:700;"
            ct = fmt_money_short(val)
        tbody += f'<td style="padding:5px 8px;text-align:right;font-size:.8rem;{cs}{base_border}">{ct}</td>'
    tbody += "</tr>"

st.markdown(f"""
<div class="card" style="overflow-x:auto;">
  <table style="width:100%;border-collapse:collapse;">
    <thead>
      <tr>
        <th style="padding:5px 8px;text-align:left;color:#66a9ff;font-size:.8rem;">WACC \\ g exp</th>
        {g_th}
      </tr>
    </thead>
    <tbody>{tbody}</tbody>
  </table>
  <div class="small" style="margin-top:8px;">Filas = WACC base ± 1.5 / 3 pp · Columnas = g base ± 1 / 2 pp</div>
</div>
""", unsafe_allow_html=True)

st.divider()

# ─────────────────────────────────────────────────────────────────────────────
# Monte Carlo opcional
# ─────────────────────────────────────────────────────────────────────────────
sims = 0
npv_valid = np.array([], dtype=float)
valid_rate = prob_neg = p50 = None
if st.toggle("Activar Monte Carlo", help="Ejercicio complementario. La lectura del caso base se determina con el VAN base."):
    if not np.isfinite(npv_base):
        st.warning("Para ejecutar Monte Carlo, primero obtené un VAN base válido.")
    elif g_exp < -1.0 or g_inf < -1.0:
        st.warning("Para ejecutar Monte Carlo, usá tasas de crecimiento de −100 % o más.")
    else:
        sims = MC_SIMS
        npv_valid = run_monte_carlo(sims, fcf_y1_calc, n_years, g_exp, g_inf, wacc, capex0)
        valid_rate = npv_valid.size / sims
        valid_count = f"{npv_valid.size:,}".replace(",", ".")
        total_count = f"{sims:,}".replace(",", ".")
        st.caption(
            "Variaciones desde el caso base: WACC ±2 p.p., crecimiento proyectado ±3 p.p., "
            "inversión inicial ±10 % y flujo del primer año ±15 %."
        )
        st.caption(f"Escenarios válidos: {valid_count} de {total_count}.")
        if npv_valid.size:
            prob_neg = float((npv_valid < 0).mean())
            p50 = float(np.median(npv_valid))
            st.metric("Escenarios válidos con VAN negativo", f"{prob_neg:.1%}")
            fig_hist = go.Figure(go.Histogram(x=npv_valid, nbinsx=35, marker_color="#66a9ff"))
            if npv_valid.min() < 0 < npv_valid.max():
                fig_hist.add_vline(x=0, line_color="#ff5d5d", annotation_text="VAN = 0")
            fig_hist.update_layout(
                xaxis_title=f"VAN simulado ({CURRENCY})",
                yaxis_title="Escenarios",
                height=260,
                margin=dict(l=10, r=10, t=15, b=10),
            )
            st.plotly_chart(fig_hist, config={"displayModeBar": False})
        else:
            st.warning("Ningún escenario permitió calcular un VAN. Revisá los supuestos del caso base.")

# ─────────────────────────────────────────────────────────────────────────────
# Export — TXT + PDF
# ─────────────────────────────────────────────────────────────────────────────
st.header("📥 Export")

onepager = rep.OnePager(
    institution="Universidad San Ignacio de Loyola (USIL)",
    program="Maestría en Administración de Negocios (MBA)",
    course="Proyectos de Inversión / Valuation",
    currency=CURRENCY,
    project=project,
    responsible=responsible,
    programa=programa,
    integrantes=integrantes,
    report_date=date.today().isoformat(),
    verdict=verdict,
    rationale=rationale,
    npv_base=float(npv_base)  if np.isfinite(npv_base)  else None,
    irr_base=float(irr_base)  if irr_base is not None   else None,
    payback_simple=float(pb_simple)     if pb_simple is not None else None,
    payback_discounted=float(pb_disc)   if pb_disc   is not None else None,
    n_years=int(n_years),
    g_exp=float(g_exp), g_inf=float(g_inf),
    wacc=float(wacc), ke=float(ke), kd=float(kd),
    capex0=float(capex0), fcf1=float(fcf_y1_calc),
    ebit=float(ebit), nopat=float(nopat),
    delta_wc=float(delta_wc), capex_y1=float(capex_y1),
    pv_fcf=float(pv_fcf) if np.isfinite(pv_fcf) else None,
    pv_tv=float(pv_tv)   if np.isfinite(pv_tv)  else None,
    tv=float(tv)          if np.isfinite(tv)      else None,
    sims=int(sims),
    valid_rate=valid_rate,
    prob_neg=prob_neg,
    p50=p50,
    checks=[(a, bool(b)) for a, b in checks],
    fcf_years=[float(x) for x in fcf_series],
    dep_y1=float(dep_y1),
    irr_includes_terminal=bool(valid_tv),
)

col_dl1, col_dl2 = st.columns(2, gap="medium")
with col_dl1:
    onepager_txt = rep.build_onepager_text(onepager)
    st.download_button("⬇️ Descargar One-Pager (TXT)", data=onepager_txt.encode("utf-8"),
                       file_name="one_pager_usil.txt", mime="text/plain", use_container_width=True)
with col_dl2:
    if rep.REPORTLAB_OK:
        hist_counts, hist_edges = None, None
        if npv_valid.size:
            hist_counts, hist_edges = np.histogram(npv_valid, bins=36)
        pdf_bytes = rep.generate_onepager_pdf(onepager, hist_counts, hist_edges)
        st.download_button("⬇️ Descargar One-Pager (PDF premium)", data=pdf_bytes,
                           file_name="one_pager_usil.pdf", mime="application/pdf", use_container_width=True)
    else:
        st.info("Para exportar PDF, instalar `reportlab`.")
