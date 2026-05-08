import io
import os
import math
import tempfile
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
import matplotlib.ticker as mticker
from reportlab.lib import colors
from reportlab.lib.pagesizes import letter
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.lib.units import inch
from reportlab.platypus import (
    SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle,
    Image, PageBreak, KeepTogether, HRFlowable
)
from reportlab.lib.enums import TA_LEFT, TA_CENTER, TA_RIGHT
from datetime import datetime
from zoneinfo import ZoneInfo
from server.services.pricing import CONTRACT_MULTIPLIER
import logging

logger = logging.getLogger(__name__)

PAGE_WIDTH = letter[0] - 1.5 * inch


def _col_widths(weights):
    total = sum(weights)
    return [PAGE_WIDTH * w / total for w in weights]


NAVY = '#1e293b'
BLUE = '#3b82f6'
BLUE_DARK = '#1d4ed8'
SLATE_800 = '#1e293b'
SLATE_600 = '#475569'
SLATE_400 = '#94a3b8'
SLATE_200 = '#e2e8f0'
SLATE_100 = '#f1f5f9'
SLATE_50 = '#f8fafc'
GREEN = '#10b981'
RED = '#ef4444'
WHITE = '#ffffff'


def _fmt_dollar(v):
    if v is None:
        return "N/A"
    if float(v) == int(v):
        return f"${int(v):,}"
    return f"${v:,.2f}"


def _fmt_pct(v):
    if v is None:
        return "N/A"
    return f"{v:.1%}"


def _fmt_premium(v):
    if v is None:
        return "N/A"
    return f"${v:,.2f}"


def _create_styles():
    styles = getSampleStyleSheet()
    styles.add(ParagraphStyle(
        name='DocTitle',
        parent=styles['Title'],
        fontSize=22,
        leading=26,
        textColor=colors.HexColor(NAVY),
        spaceAfter=4,
        fontName='Helvetica-Bold',
    ))
    styles.add(ParagraphStyle(
        name='Subtitle',
        parent=styles['Normal'],
        fontSize=10,
        textColor=colors.HexColor(SLATE_400),
        spaceAfter=2,
        fontName='Helvetica',
    ))
    styles.add(ParagraphStyle(
        name='SectionHeader',
        parent=styles['Heading2'],
        fontSize=13,
        leading=16,
        spaceAfter=8,
        spaceBefore=18,
        textColor=colors.HexColor(BLUE_DARK),
        fontName='Helvetica-Bold',
    ))
    styles.add(ParagraphStyle(
        name='BodyText2',
        parent=styles['Normal'],
        fontSize=9,
        leading=13,
        textColor=colors.HexColor(SLATE_600),
        fontName='Helvetica',
    ))
    styles.add(ParagraphStyle(
        name='CellRight',
        parent=styles['Normal'],
        alignment=TA_RIGHT,
        fontSize=9,
        fontName='Helvetica',
    ))
    styles.add(ParagraphStyle(
        name='CellLeft',
        parent=styles['Normal'],
        alignment=TA_LEFT,
        fontSize=9,
        fontName='Helvetica',
    ))
    styles.add(ParagraphStyle(
        name='Footnote',
        parent=styles['Normal'],
        fontSize=7,
        leading=10,
        textColor=colors.HexColor(SLATE_400),
        fontName='Helvetica',
    ))
    styles.add(ParagraphStyle(
        name='AppendixTitle',
        parent=styles['Title'],
        fontSize=18,
        leading=22,
        textColor=colors.HexColor(NAVY),
        spaceAfter=8,
        fontName='Helvetica-Bold',
    ))
    return styles


def _modern_table_style(header_bg=NAVY, has_header=True):
    style_commands = [
        ('FONTNAME', (0, 0), (-1, -1), 'Helvetica'),
        ('FONTSIZE', (0, 0), (-1, -1), 8.5),
        ('TEXTCOLOR', (0, 0), (-1, -1), colors.HexColor(SLATE_800)),
        ('BOTTOMPADDING', (0, 1), (-1, -1), 5),
        ('TOPPADDING', (0, 1), (-1, -1), 5),
        ('LEFTPADDING', (0, 0), (-1, -1), 10),
        ('RIGHTPADDING', (0, 0), (-1, -1), 10),
        ('ROWBACKGROUNDS', (0, 1 if has_header else 0), (-1, -1), [colors.white, colors.HexColor(SLATE_50)]),
        ('GRID', (0, 0), (-1, -1), 0.5, colors.HexColor(SLATE_200)),
        ('VALIGN', (0, 0), (-1, -1), 'MIDDLE'),
    ]
    if has_header:
        style_commands.extend([
            ('BACKGROUND', (0, 0), (-1, 0), colors.HexColor(header_bg)),
            ('TEXTCOLOR', (0, 0), (-1, 0), colors.white),
            ('FONTNAME', (0, 0), (-1, 0), 'Helvetica-Bold'),
            ('FONTSIZE', (0, 0), (-1, 0), 8.5),
            ('BOTTOMPADDING', (0, 0), (-1, 0), 8),
            ('TOPPADDING', (0, 0), (-1, 0), 8),
        ])
    return TableStyle(style_commands)


def _kv_table_style():
    return TableStyle([
        ('FONTNAME', (0, 0), (0, -1), 'Helvetica-Bold'),
        ('FONTNAME', (1, 0), (1, -1), 'Courier'),
        ('FONTSIZE', (0, 0), (-1, -1), 9),
        ('TEXTCOLOR', (0, 0), (0, -1), colors.HexColor(SLATE_600)),
        ('TEXTCOLOR', (1, 0), (1, -1), colors.HexColor(NAVY)),
        ('BOTTOMPADDING', (0, 0), (-1, -1), 4),
        ('TOPPADDING', (0, 0), (-1, -1), 4),
        ('LEFTPADDING', (0, 0), (-1, -1), 10),
        ('RIGHTPADDING', (0, 0), (-1, -1), 10),
        ('LINEBELOW', (0, 0), (-1, -1), 0.5, colors.HexColor(SLATE_200)),
        ('ROWBACKGROUNDS', (0, 0), (-1, -1), [colors.white, colors.HexColor(SLATE_50)]),
        ('VALIGN', (0, 0), (-1, -1), 'MIDDLE'),
    ])


def _section_divider():
    return HRFlowable(
        width="100%",
        thickness=0.5,
        color=colors.HexColor(SLATE_200),
        spaceBefore=12,
        spaceAfter=6,
    )


def _chart_style():
    plt.rcParams.update({
        'font.family': 'sans-serif',
        'font.size': 9,
        'axes.spines.top': False,
        'axes.spines.right': False,
    })


def _finalize_chart(fig, ax, filename):
    ax.yaxis.set_major_formatter(mticker.FuncFormatter(lambda x, p: f'${x:,.0f}'))
    ax.tick_params(colors=SLATE_600, labelsize=8)
    ax.grid(True, alpha=0.15, color=SLATE_400)
    for spine in ax.spines.values():
        spine.set_color(SLATE_200)
    ax.legend(fontsize=7.5, frameon=True, fancybox=True, shadow=False,
              edgecolor=SLATE_200, framealpha=0.95, loc='best')
    fig.subplots_adjust(left=0.12, right=0.95, top=0.90, bottom=0.14)
    plt.savefig(filename, dpi=180, bbox_inches='tight', pad_inches=0.15, facecolor='white')
    plt.close()
    plt.rcParams.update(plt.rcParamsDefault)


def _classify_strategy(legs):
    breakpoints = sorted(set(leg.get("strike", 0) for leg in legs if leg.get("strike")))
    has_put = any(str(leg.get("option_type", "")).lower() == "put" for leg in legs)
    has_call = any(str(leg.get("option_type", "")).lower() == "call" for leg in legs)

    if has_put and has_call and len(breakpoints) >= 2:
        if len(breakpoints) == 2:
            return "COLLAR_2KINK", breakpoints
        return "MULTI_KINK", breakpoints
    if len(breakpoints) == 1 and has_put and not has_call:
        return "PUT_OVERLAY_1KINK", breakpoints
    if len(breakpoints) == 1 and has_call and not has_put:
        return "CALL_OVERLAY_1KINK", breakpoints
    if len(breakpoints) >= 2:
        return "MULTI_KINK", breakpoints
    return "NO_KINK", breakpoints


def _estimate_expected_move(S0, IV, DTE):
    T = max(DTE, 1) / 365.0
    return S0 * IV * math.sqrt(T)


def _choose_range_width(S0, EM):
    return max(4.0 * EM, 0.40 * S0)


def _choose_x_range(strat_type, S0, breakpoints, R_base):
    if strat_type == "COLLAR_2KINK":
        Kp = min(breakpoints)
        Kc = max(breakpoints)
        delta = Kc - Kp
        R = 2.0 * delta
        x_min = Kp - 0.5 * delta
        x_max = Kc + 0.5 * delta
        return x_min, x_max

    if strat_type == "PUT_OVERLAY_1KINK":
        K = breakpoints[0]
        R = R_base
        x_min = K - 0.25 * R
        x_max = x_min + R
        return x_min, x_max

    if strat_type == "CALL_OVERLAY_1KINK":
        K = breakpoints[0]
        R = R_base
        x_max = K + 0.25 * R
        x_min = x_max - R
        return x_min, x_max

    if strat_type == "MULTI_KINK":
        Kmin = min(breakpoints)
        Kmax = max(breakpoints)
        span = Kmax - Kmin
        R = max(2.0 * span, R_base)
        center = (Kmin + Kmax) / 2.0
        x_min = center - 0.5 * R
        x_max = center + 0.5 * R
        return x_min, x_max

    R = R_base
    x_min = S0 - 0.5 * R
    x_max = S0 + 0.5 * R
    return x_min, x_max


def _apply_guardrails(x_min, x_max, S0, breakpoints):
    x_min = max(x_min, 0.01)
    if x_max <= x_min:
        x_max = x_min * 1.10

    R = x_max - x_min
    if S0 < x_min or S0 > x_max:
        x_min = max(S0 - 0.5 * R, 0.01)
        x_max = x_min + R

    for _ in range(20):
        if all(x_min < b < x_max for b in breakpoints):
            break
        center = (x_min + x_max) / 2.0
        R = (x_max - x_min) * 1.25
        x_min = max(center - 0.5 * R, 0.01)
        x_max = center + 0.5 * R

    return x_min, x_max


def _interp_value(x_target, prices, values):
    if x_target <= prices[0]:
        return values[0]
    if x_target >= prices[-1]:
        return values[-1]
    for i in range(1, len(prices)):
        if prices[i] >= x_target:
            t = (x_target - prices[i - 1]) / (prices[i] - prices[i - 1]) if prices[i] != prices[i - 1] else 0
            return values[i - 1] + t * (values[i] - values[i - 1])
    return values[-1]


def _choose_y_range(key_y):
    y_min = min(key_y)
    y_max = max(key_y)
    if y_max == y_min:
        pad = max(1.0, abs(y_max) * 0.05)
        return y_min - pad, y_max + pad
    pad = 0.08 * (y_max - y_min)
    return y_min - pad, y_max + pad


def _linspace(a, b, n):
    if n <= 1:
        return [float(a)]
    step = (b - a) / (n - 1)
    return [float(a) + i * step for i in range(n)]


def _legs_for_expiration(legs, expiration_str=None):
    if not expiration_str:
        return list(legs or [])
    out = []
    for leg in legs or []:
        if str(leg.get("expiration", "")) == str(expiration_str):
            out.append(leg)
    return out


def _overlay_pl_at_expiration(legs, S):
    total = 0.0
    for leg in legs or []:
        opt_type = str(leg.get("option_type", "")).lower()
        side = str(leg.get("side", "")).lower()
        K = float(leg.get("strike") or 0.0)
        contracts = float(leg.get("contracts") or 0.0)
        prem = float(leg.get("premium") or 0.0)

        if opt_type == "call":
            intrinsic = max(S - K, 0.0)
        elif opt_type == "put":
            intrinsic = max(K - S, 0.0)
        else:
            continue

        sign = 1.0 if side == "long" else -1.0
        total += sign * (intrinsic - prem) * contracts * CONTRACT_MULTIPLIER

    return total


def _underlying_pl_from_cost_basis(S, cost_basis_per_share, shares):
    cb = float(cost_basis_per_share or 0.0)
    sh = float(shares or 0.0)
    return (float(S) - cb) * sh


def _build_kink_aware_x(spot, legs, iv=0.30, dte=30.0, N=260):
    strat_type, breakpoints = _classify_strategy(legs or [])

    EM = _estimate_expected_move(float(spot), float(iv or 0.30), float(dte or 30.0))
    R_base = _choose_range_width(float(spot), EM)

    if breakpoints:
        x_min, x_max = _choose_x_range(strat_type, float(spot), breakpoints, R_base)
    else:
        x_min, x_max = _choose_x_range("NO_KINK", float(spot), [], R_base)

    x_min, x_max = _apply_guardrails(x_min, x_max, float(spot), breakpoints)

    base = _linspace(x_min, x_max, N)
    x = sorted(set(base + breakpoints + [x_min, x_max]))
    return x, x_min, x_max, breakpoints, strat_type


def _choose_y_range_from_function(x_min, x_max, spot, breakpoints, y_func):
    key_x = sorted(set([x_min, x_max, float(spot)] + [b for b in breakpoints if x_min <= b <= x_max]))
    key_y = [float(y_func(kx)) for kx in key_x]
    return _choose_y_range(key_y)


def _set_smart_axes(ax, prices, values, S, legs=None, iv=0.30, dte=30.0):
    if not legs:
        legs = []

    strat_type, breakpoints = _classify_strategy(legs)
    EM = _estimate_expected_move(S, iv, dte)
    R_base = _choose_range_width(S, EM)

    if breakpoints:
        x_min, x_max = _choose_x_range(strat_type, S, breakpoints, R_base)
    else:
        x_min, x_max = _choose_x_range("NO_KINK", S, [], R_base)

    x_min, x_max = _apply_guardrails(x_min, x_max, S, breakpoints)

    ax.set_xlim(x_min, x_max)

    key_x = sorted(set([x_min, x_max, S] + [b for b in breakpoints if x_min <= b <= x_max]))
    key_y = [_interp_value(kx, prices, values) for kx in key_x]

    y_lo, y_hi = _choose_y_range(key_y)
    ax.set_ylim(y_lo, y_hi)


def _strategy_chart_label(strategy_type):
    labels = {
        "Collar": "Underlying + Collar",
        "Partial Collar": "Underlying + Partial Collar",
        "Covered Call": "Underlying + Covered Call",
        "Partial Covered Call": "Underlying + Partial Covered Call",
        "Protective Put": "Underlying + Protective Put",
        "Partial Protective Put": "Underlying + Partial Protective Put",
        "Reverse Collar": "Underlying + Reverse Collar",
        "Sequential Collar Overlay": "Underlying + Sequential Collar",
        "Sequential Covered Call": "Underlying + Sequential Covered Call",
    }
    return labels.get(strategy_type, "Underlying + Strategy")


def _metrics_section_header(strategy_type):
    headers = {
        "Collar": "Collar Summary Metrics",
        "Partial Collar": "Partial Collar Summary Metrics",
        "Covered Call": "Covered Call Summary Metrics",
        "Partial Covered Call": "Partial Covered Call Summary Metrics",
        "Protective Put": "Protective Put Summary Metrics",
        "Partial Protective Put": "Partial Protective Put Summary Metrics",
        "Reverse Collar": "Reverse Collar Summary Metrics",
        "Sequential Collar Overlay": "Sequential Collar Summary Metrics",
        "Sequential Covered Call": "Sequential Covered Call Summary Metrics",
    }
    return headers.get(strategy_type, "Strategy Summary Metrics")




def _generate_position_chart(grid, S, cost_basis, shares, filename, strategy_type="Custom Strategy", scenario_analysis=None, legs=None, iv=0.30, dte=30.0):
    active_legs = list(legs or [])

    x, x_min, x_max, breakpoints, strat_type = _build_kink_aware_x(S, active_legs, iv=iv, dte=dte, N=300)

    underlying = []
    combined = []
    for px in x:
        u = _underlying_pl_from_cost_basis(px, cost_basis, shares)
        o = _overlay_pl_at_expiration(active_legs, px)
        underlying.append(u)
        combined.append(u + o)

    _chart_style()
    fig, ax = plt.subplots(figsize=(7, 3.8))
    fig.patch.set_facecolor('white')
    ax.set_facecolor('white')

    ax.fill_between(x, 0, combined, where=[c >= 0 for c in combined],
                     alpha=0.08, color=GREEN, interpolate=True)
    ax.fill_between(x, 0, combined, where=[c < 0 for c in combined],
                     alpha=0.08, color=RED, interpolate=True)

    ax.plot(x, underlying, label='Underlying Only', color=SLATE_400,
            linewidth=1.2, linestyle='--', alpha=0.7)
    combined_label = _strategy_chart_label(strategy_type)
    ax.plot(x, combined, label=combined_label, color=BLUE,
            linewidth=2.2)
    ax.axhline(y=0, color=SLATE_400, linewidth=0.5, alpha=0.5)
    ax.axvline(x=S, color=RED, linewidth=1, linestyle=':',
               alpha=0.6, label=f'Current ${S:,.0f}')

    ax.set_xlim(x_min, x_max)

    y_lo, y_hi = _choose_y_range_from_function(
        x_min, x_max, S, breakpoints,
        y_func=lambda kx: _underlying_pl_from_cost_basis(kx, cost_basis, shares) + _overlay_pl_at_expiration(active_legs, kx)
    )
    ax.set_ylim(y_lo, y_hi)

    ax.set_xlabel('Stock Price at Expiration', fontsize=8.5, color=SLATE_600, labelpad=8)
    ax.set_ylabel('Total P&L ($)', fontsize=8.5, color=SLATE_600, labelpad=8)
    ax.set_title('Total P&L at Expiration (From Cost Basis)', fontsize=11, fontweight='bold',
                 color=NAVY, pad=10)
    _finalize_chart(fig, ax, filename)


def _generate_strategy_chart(grid, S, filename, strategy_type="Custom Strategy", scenario_analysis=None, legs=None, iv=0.30, dte=30.0):
    active_legs = list(legs or [])

    x, x_min, x_max, breakpoints, strat_type = _build_kink_aware_x(S, active_legs, iv=iv, dte=dte, N=300)

    strategy = [_overlay_pl_at_expiration(active_legs, px) for px in x]

    _chart_style()
    fig, ax = plt.subplots(figsize=(7, 3.8))
    fig.patch.set_facecolor('white')
    ax.set_facecolor('white')

    ax.fill_between(x, 0, strategy, where=[s >= 0 for s in strategy],
                     alpha=0.08, color=GREEN, interpolate=True)
    ax.fill_between(x, 0, strategy, where=[s < 0 for s in strategy],
                     alpha=0.08, color=RED, interpolate=True)

    ax.plot(x, strategy, label="Options Overlay P&L", color='#7c3aed',
            linewidth=2.2)
    ax.axhline(y=0, color=SLATE_400, linewidth=0.5, alpha=0.5)
    ax.axvline(x=S, color=RED, linewidth=1, linestyle=':',
               alpha=0.6, label=f'Current ${S:,.0f}')

    ax.set_xlim(x_min, x_max)

    y_lo, y_hi = _choose_y_range_from_function(
        x_min, x_max, S, breakpoints,
        y_func=lambda kx: _overlay_pl_at_expiration(active_legs, kx)
    )
    ax.set_ylim(y_lo, y_hi)

    ax.set_xlabel('Stock Price at Expiration', fontsize=8.5, color=SLATE_600, labelpad=8)
    ax.set_ylabel('Options Overlay P&L ($)', fontsize=8.5, color=SLATE_600, labelpad=8)
    ax.set_title("Options Overlay P&L at Expiration", fontsize=11, fontweight='bold',
                 color=NAVY, pad=10)
    _finalize_chart(fig, ax, filename)


def _generate_yield_curve_chart(curve_data, filename):
    maturities = curve_data.get("maturities", [])
    rates = curve_data.get("rates", [])
    labels = curve_data.get("labels", [str(m) for m in maturities])

    plt.rcParams.update({
        'font.family': 'sans-serif',
        'font.size': 9,
        'axes.spines.top': False,
        'axes.spines.right': False,
    })

    fig, ax = plt.subplots(figsize=(6, 2.8))
    fig.patch.set_facecolor('white')
    ax.set_facecolor('white')

    ax.plot(range(len(rates)), [r * 100 for r in rates],
            marker='o', color=BLUE, linewidth=2, markersize=5,
            markerfacecolor=WHITE, markeredgecolor=BLUE, markeredgewidth=1.5)
    ax.fill_between(range(len(rates)), [r * 100 for r in rates],
                     alpha=0.06, color=BLUE)
    ax.set_xticks(range(len(labels)))
    ax.set_xticklabels(labels, fontsize=7, rotation=45)
    ax.set_ylabel('Yield (%)', fontsize=9, color=SLATE_600)
    ax.set_title(f'Treasury Yield Curve ({curve_data.get("date", "")})',
                 fontsize=10, fontweight='bold', color=NAVY, pad=10)
    ax.tick_params(colors=SLATE_600, labelsize=8)
    ax.grid(True, alpha=0.15, color=SLATE_400)

    for spine in ax.spines.values():
        spine.set_color(SLATE_200)

    fig.subplots_adjust(left=0.10, right=0.95, top=0.88, bottom=0.18)
    plt.savefig(filename, dpi=180, bbox_inches='tight', pad_inches=0.15, facecolor='white')
    plt.close()
    plt.rcParams.update(plt.rcParamsDefault)


def _validate_pdf_data(position, metrics, legs, scenario_analysis):
    errors = []
    shares = position.get("shares", 0)
    net_premium = metrics.get("net_premium", 0)
    net_prem_check = 0.0
    for leg in legs:
        sign = 1 if leg["side"] == "long" else -1
        net_prem_check += (-sign) * leg["contracts"] * CONTRACT_MULTIPLIER * leg["premium"]
    if abs(net_prem_check - net_premium) > 1.0:
        errors.append(f"Net premium mismatch: computed {net_prem_check:.2f} vs reported {net_premium:.2f}")


    for s in scenario_analysis:
        expected_total = s["underlying_pnl"] + s["strategy_pnl"]
        if abs(s["combined_pnl"] - expected_total) > 1.0:
            errors.append(f"Scenario row at ${s['price']:.0f}: Total P&L {s['combined_pnl']:.2f} != Stock {s['underlying_pnl']:.2f} + Strategy {s['strategy_pnl']:.2f}")

    return errors


def _validate_probability_zones(probability_zones):
    if not probability_zones:
        return []
    errors = []
    total = sum(z["probability"] for z in probability_zones)
    if abs(total - 1.0) > 0.001:
        errors.append(f"Probability zones sum to {total:.4f}, expected 1.0")
    for z in probability_zones:
        if z["probability"] < -0.001:
            errors.append(f"Negative probability in zone '{z['zone']}': {z['probability']:.4f}")
    return errors


def generate_options_pdf(result: dict) -> bytes:
    styles = _create_styles()
    buffer = io.BytesIO()
    doc = SimpleDocTemplate(
        buffer, pagesize=letter,
        leftMargin=0.75*inch, rightMargin=0.75*inch,
        topMargin=0.6*inch, bottomMargin=0.6*inch,
    )
    elements = []

    position = result.get("position", {})
    metrics = result.get("metrics", {})
    legs = result.get("legs", [])
    grid = result.get("grid", [])
    greeks_data = result.get("greeks", [])
    warnings_list = result.get("warnings", [])
    curve_data = result.get("curve_data", {})
    settings = result.get("settings", {})
    tz = ZoneInfo(settings.get("timezone", "America/Los_Angeles"))
    now_local = datetime.now(tz)
    scenario_analysis = result.get("scenario_analysis", [])
    probability_zones = result.get("probability_zones", [])
    probability_zones_note = result.get("probability_zones_note")
    key_dates = result.get("key_dates", [])

    strategy_type = result.get("strategy_type", "Custom Strategy")

    validation_errors = _validate_pdf_data(position, metrics, legs, scenario_analysis)
    prob_errors = _validate_probability_zones(probability_zones)
    all_errors = validation_errors + prob_errors
    if all_errors:
        for err in all_errors:
            logger.error(f"PDF validation: {err}")
        raise ValueError(f"PDF validation failed: {'; '.join(all_errors)}")

    elements.append(Paragraph(f"{strategy_type} Analysis", styles['DocTitle']))
    client_name = position.get("client_name")
    if client_name:
        elements.append(Paragraph(f"Prepared for {client_name}", styles['Subtitle']))
    elements.append(Paragraph(
        f"{position.get('ticker', '')} — {strategy_type} | Generated {now_local.strftime('%B %d, %Y at %I:%M %p %Z')}",
        styles['Subtitle']
    ))
    elements.append(_section_divider())

    elements.append(Paragraph("Underlying Position Details", styles['SectionHeader']))
    shares_val = position.get("shares", 0)
    cost_basis_per = position.get("cost_basis", 0)
    spot_per = position.get("spot_price", 0)
    agg_cost = cost_basis_per * shares_val if cost_basis_per and shares_val else 0
    agg_current = spot_per * shares_val if spot_per and shares_val else 0
    underlying_data = [
        ["Ticker", position.get("ticker", "N/A")],
        ["Shares Held", f"{shares_val:,}"],
        ["Position Value", f"{_fmt_dollar(agg_current)} ({_fmt_dollar(spot_per)}/share)"],
        ["Cost Basis", f"{_fmt_dollar(agg_cost)} ({_fmt_dollar(cost_basis_per)}/share)"],
        ["Dividend Yield", _fmt_pct(position.get("dividend_yield", 0))],
    ]
    t = Table(underlying_data, colWidths=_col_widths([2, 4]))
    t.setStyle(_kv_table_style())
    elements.append(t)
    elements.append(Spacer(1, 10))

    metrics_heading = _metrics_section_header(strategy_type)
    elements.append(Paragraph(metrics_heading, styles['SectionHeader']))
    metrics_data = [
        ["Metric", "Value"],
        ["Net Premium", _fmt_dollar(metrics.get("net_premium"))],
    ]
    if metrics.get("floor_price") is not None:
        put_cov = metrics.get("put_coverage_ratio")
        floor_label = "Floor (Put Strike)"
        if put_cov is not None and put_cov < 1.0 - 1e-9:
            floor_label = f"Floor (Put Strike, {put_cov:.0%} of shares)"
        metrics_data.append([floor_label, _fmt_dollar(metrics["floor_price"])])
    if metrics.get("cap_price") is not None:
        call_cov = metrics.get("call_coverage_ratio")
        cap_label = "Cap (Call Strike)"
        if call_cov is not None and call_cov < 1.0 - 1e-9:
            cap_label = f"Cap (Call Strike, {call_cov:.0%} of shares)"
        metrics_data.append([cap_label, _fmt_dollar(metrics["cap_price"])])
    if metrics.get("min_ending_value") is not None:
        metrics_data.append(["Minimum Ending Value", _fmt_dollar(metrics["min_ending_value"])])
    if metrics.get("max_ending_value") is not None:
        metrics_data.append(["Maximum Ending Value", _fmt_dollar(metrics["max_ending_value"])])
    if metrics.get("call_covered_shares") is not None and metrics.get("call_coverage_ratio", 1.0) < 1.0 - 1e-9:
        metrics_data.append(["Call-Covered Shares", f"{metrics['call_covered_shares']:,} of {shares_val:,} ({metrics['call_coverage_ratio']:.0%})"])
    if metrics.get("put_protected_shares") is not None and metrics.get("put_coverage_ratio", 1.0) < 1.0 - 1e-9:
        metrics_data.append(["Put-Protected Shares", f"{metrics['put_protected_shares']:,} of {shares_val:,} ({metrics['put_coverage_ratio']:.0%})"])
    if metrics.get("upside_open_shares", 0) > 0:
        metrics_data.append(["Upside-Open Shares", f"{metrics['upside_open_shares']:,}"])
    if metrics.get("downside_unprotected_shares", 0) > 0:
        metrics_data.append(["Downside-Unprotected Shares", f"{metrics['downside_unprotected_shares']:,}"])
    metrics_data.append([metrics.get("worst_label", "Min Total P&L"), "Unlimited" if metrics.get("downside_unlimited") else _fmt_dollar(metrics.get("max_loss_from_basis", 0))])
    metrics_data.append([metrics.get("best_label", "Max Total P&L"), "Unlimited" if metrics.get("upside_unlimited") else _fmt_dollar(metrics.get("max_gain_from_basis", 0))])
    if metrics.get("breakeven_note"):
        metrics_data.append(["Breakeven", "N/A *"])
    if metrics.get("prob_called") is not None:
        metrics_data.append(["Prob. Called (Upside)", _fmt_pct(metrics.get("prob_called"))])
    if metrics.get("prob_put_exercise") is not None:
        metrics_data.append(["Prob. Put Exercise", _fmt_pct(metrics.get("prob_put_exercise"))])
    t = Table(metrics_data, colWidths=_col_widths([3, 3]))
    style = _modern_table_style(header_bg=NAVY)
    style.add('ALIGN', (1, 0), (1, -1), 'RIGHT')
    style.add('FONTNAME', (1, 1), (1, -1), 'Courier')
    t.setStyle(style)
    elements.append(t)
    if metrics.get("breakeven_note"):
        elements.append(Spacer(1, 2))
        elements.append(Paragraph(f"* {metrics['breakeven_note']}", styles['Footnote']))
    elements.append(Spacer(1, 10))

    elements.append(Paragraph("Strategy Legs", styles['SectionHeader']))
    leg_header = ["Type", "Side", "Strike", "Expiry", "Qty", "Premium/Share", "IV"]
    leg_rows = [leg_header]
    for l in legs:
        leg_rows.append([
            l.get("option_type", "").title(),
            l.get("side", "").title(),
            _fmt_dollar(l.get("strike")),
            str(l.get("expiration", "")),
            str(l.get("contracts", 0)),
            _fmt_premium(l.get("premium")),
            _fmt_pct(l.get("iv")),
        ])
    t = Table(leg_rows, colWidths=_col_widths([1.2, 1, 1.2, 1.4, 0.6, 1.4, 0.8]))
    style = _modern_table_style(header_bg=SLATE_800)
    style.add('ALIGN', (2, 0), (-1, -1), 'RIGHT')
    style.add('FONTNAME', (2, 1), (-1, -1), 'Courier')
    t.setStyle(style)
    elements.append(t)

    elements.append(PageBreak())
    if scenario_analysis:
        scen_header = ["Price (ST)", "Price Chg", "Stock P&L", "Options Overlay P&L", "Total P&L"]
        scen_rows = [scen_header]
        strike_row_indices = []
        for s in scenario_analysis:
            label = _fmt_dollar(s["price"])
            if s.get("at_strike"):
                label = f"{label} \u25cf"
            scen_rows.append([
                label,
                f"{s['pct_change']:+.1%}",
                _fmt_dollar(s["underlying_pnl"]),
                _fmt_dollar(s["strategy_pnl"]),
                _fmt_dollar(s["combined_pnl"]),
            ])
            if s.get("at_strike"):
                strike_row_indices.append(len(scen_rows) - 1)
        t = Table(scen_rows, colWidths=_col_widths([1.2, 1, 1.5, 1.8, 1.5]))
        style = _modern_table_style(header_bg=NAVY)
        style.add('ALIGN', (0, 0), (-1, -1), 'RIGHT')
        style.add('FONTNAME', (0, 1), (-1, -1), 'Courier')
        for ri in strike_row_indices:
            style.add('BACKGROUND', (0, ri), (-1, ri), colors.HexColor("#EFF6FF"))
            style.add('FONTNAME', (0, ri), (-1, ri), 'Courier-Bold')
        t.setStyle(style)
        elements.append(Paragraph("Scenario Analysis", styles['SectionHeader']))
        elements.append(t)
        elements.append(Spacer(1, 4))
        elements.append(Paragraph(
            "Total P&L = Stock P&L + Options Overlay P&L on every row. \u25cf indicates option strikes.",
            styles['Footnote']
        ))

    avg_iv = sum(leg.get("iv", 0.30) for leg in legs) / max(len(legs), 1)
    avg_dte = 30
    if key_dates:
        dte_vals = [kd.get("dte", 30) for kd in key_dates if kd.get("dte")]
        if dte_vals:
            avg_dte = sum(dte_vals) / len(dte_vals)

    if grid:
        elements.append(Spacer(1, 10))
        pos_chart_file = tempfile.NamedTemporaryFile(suffix='.png', delete=False)
        _generate_position_chart(
            grid, position.get("spot_price", 100),
            position.get("cost_basis"), position.get("shares", 0),
            pos_chart_file.name, strategy_type=strategy_type,
            scenario_analysis=scenario_analysis,
            legs=legs, iv=avg_iv, dte=avg_dte
        )
        elements.append(KeepTogether([
            Image(pos_chart_file.name, width=6.5*inch, height=3.5*inch),
        ]))

    elements.append(PageBreak())
    if grid:
        strat_chart_file = tempfile.NamedTemporaryFile(suffix='.png', delete=False)
        _generate_strategy_chart(grid, position.get("spot_price", 100), strat_chart_file.name, strategy_type=strategy_type, scenario_analysis=scenario_analysis, legs=legs, iv=avg_iv, dte=avg_dte)
        elements.append(KeepTogether([
            Image(strat_chart_file.name, width=6.5*inch, height=3.5*inch),
            Spacer(1, 4),
            Paragraph(
                "Options-only P&L at expiration, excluding underlying stock position.",
                styles['Footnote']
            ),
        ]))
        elements.append(Spacer(1, 10))

    if key_dates:
        dates_header = ["Leg", "Expiration", "Days to Expiration"]
        dates_rows = [dates_header]
        for kd in key_dates:
            dates_rows.append([
                kd["label"],
                kd["expiration"],
                f"{kd['dte']:,}",
            ])
        t = Table(dates_rows, colWidths=_col_widths([3, 2, 2]))
        style = _modern_table_style(header_bg=NAVY)
        style.add('ALIGN', (1, 0), (-1, -1), 'RIGHT')
        style.add('FONTNAME', (2, 1), (2, -1), 'Courier')
        t.setStyle(style)
        elements.append(KeepTogether([
            Paragraph("Key Dates", styles['SectionHeader']),
            t,
        ]))

    elements.append(PageBreak())
    if probability_zones:
        prob_header = ["Price Zone", "Probability"]
        prob_rows = [prob_header]
        for pz in probability_zones:
            prob_rows.append([
                pz["zone"],
                f"{pz['probability']:.1%}",
            ])
        t = Table(prob_rows, colWidths=_col_widths([3, 2]))
        style = _modern_table_style(header_bg=NAVY)
        style.add('ALIGN', (1, 0), (-1, -1), 'RIGHT')
        style.add('FONTNAME', (1, 1), (1, -1), 'Courier')
        t.setStyle(style)
        elements.append(KeepTogether([
            Paragraph("Probability Analysis", styles['SectionHeader']),
            t,
            Spacer(1, 4),
            Paragraph(
                "Probabilities estimated from a single lognormal distribution using average implied volatility. "
                "Zones sum to 100%. Actual outcomes may differ.",
                styles['Footnote']
            ),
        ]))
    elif probability_zones_note:
        elements.append(KeepTogether([
            Paragraph("Probability Analysis", styles['SectionHeader']),
            Spacer(1, 4),
            Paragraph(probability_zones_note, styles['Footnote']),
        ]))

    elements.append(PageBreak())
    elements.append(Paragraph("Appendix", styles['AppendixTitle']))
    elements.append(_section_divider())

    elements.append(Paragraph("Payoff Table", styles['SectionHeader']))
    step = max(1, len(grid) // 30)
    payoff_header = ["Price (ST)", "Stock P&L", "Total P&L"]
    payoff_rows = [payoff_header]
    for i in range(0, len(grid), step):
        g = grid[i]
        payoff_rows.append([
            _fmt_dollar(g["price"]),
            _fmt_dollar(g["underlying_pnl"]),
            _fmt_dollar(g["combined_pnl"]),
        ])
    t = Table(payoff_rows, colWidths=_col_widths([2, 2.5, 2.5]))
    style = _modern_table_style(header_bg=SLATE_800)
    style.add('ALIGN', (0, 0), (-1, -1), 'RIGHT')
    style.add('FONTNAME', (0, 1), (-1, -1), 'Courier')
    t.setStyle(style)
    elements.append(t)

    elements.append(PageBreak())
    if greeks_data:
        elements.append(Paragraph("Greeks (Total Position Exposure)", styles['SectionHeader']))
        greek_header = ["Leg", "Delta", "Gamma", "Vega", "Theta/Day"]
        greek_rows = [greek_header]
        for g in greeks_data:
            greek_rows.append([
                g.get("label", ""),
                f"{g.get('delta', 0):,.2f}",
                f"{g.get('gamma', 0):,.4f}",
                f"{g.get('vega', 0):,.2f}",
                f"{g.get('theta_daily', 0):,.2f}",
            ])
        t = Table(greek_rows, colWidths=_col_widths([2.5, 1, 1, 1, 1]))
        style = _modern_table_style(header_bg=SLATE_800)
        style.add('ALIGN', (1, 0), (-1, -1), 'RIGHT')
        style.add('FONTNAME', (1, 1), (-1, -1), 'Courier')
        t.setStyle(style)
        elements.append(t)
        elements.append(Spacer(1, 2))
        elements.append(Paragraph(
            "Greeks shown are total position exposure (scaled by share count and contract multiplier). "
            "Vega is per 1% change in implied volatility.",
            styles['Footnote']
        ))

    if curve_data and curve_data.get("rates"):
        elements.append(Spacer(1, 14))
        elements.append(Paragraph("Yield Curve Used", styles['SectionHeader']))
        curve_file = tempfile.NamedTemporaryFile(suffix='.png', delete=False)
        _generate_yield_curve_chart(curve_data, curve_file.name)
        elements.append(Image(curve_file.name, width=5.5*inch, height=2.6*inch))

    elements.append(Spacer(1, 14))
    elements.append(Paragraph("Data Sources & Methodology", styles['SectionHeader']))
    elements.append(Paragraph(
        f"Market data sourced from {position.get('data_source', 'Yahoo Finance')} as of "
        f"{now_local.strftime('%B %d, %Y')}. "
        f"Options pricing uses Black-Scholes model with continuous dividend yield. "
        f"Greeks computed at valuation time. Payoff analysis is expiration-only. "
        f"Risk-free rates interpolated from Treasury yield curve ({curve_data.get('source', 'N/A')}). "
        f"All computations maintain full floating-point precision internally; displayed values are rounded for presentation. "
        f"Tax estimates use simplified rates and are not tax advice.",
        styles['BodyText2']
    ))
    overrides = result.get("overrides", [])
    if overrides:
        elements.append(Spacer(1, 4))
        elements.append(Paragraph("Overrides applied: " + ", ".join(overrides), styles['Footnote']))

    tax_rate = settings.get("tax_ltcg", 0.20)
    state_rate = settings.get("tax_state", 0.05)
    stcg_rate = settings.get("tax_stcg", 0.37)
    combined_ltcg = tax_rate + state_rate
    combined_stcg = stcg_rate + state_rate
    net_prem = metrics.get("net_premium", 0)
    after_tax_prem_stcg = net_prem * (1 - combined_stcg)

    tax_data = [
        ["Item", "Pre-Tax", "After-Tax (Est.)"],
        ["Net Premium (as STCG)", _fmt_dollar(net_prem), _fmt_dollar(after_tax_prem_stcg)],
    ]
    cost_basis_val = position.get("cost_basis", 0)
    shares_val_tax = position.get("shares", 0)
    best_combined = metrics.get("max_gain_from_basis", 0)
    worst_combined = metrics.get("max_loss_from_basis", 0)
    if cost_basis_val and shares_val_tax:
        if metrics.get("upside_unlimited"):
            tax_data.append(["Best Case Total P&L", "Unlimited", "Unlimited"])
        else:
            best_tax = best_combined * combined_ltcg if best_combined > 0 else 0
            tax_data.append(["Best Case Total P&L", _fmt_dollar(best_combined), _fmt_dollar(best_combined - best_tax)])
        if metrics.get("downside_unlimited"):
            tax_data.append(["Worst Case Total P&L", "Unlimited", "Unlimited"])
        else:
            worst_tax = worst_combined * combined_ltcg if worst_combined > 0 else 0
            tax_data.append(["Worst Case Total P&L", _fmt_dollar(worst_combined), _fmt_dollar(worst_combined - abs(worst_tax))])
    tax_data.append(["", "", f"(STCG: {stcg_rate:.0%}, LTCG: {tax_rate:.0%}, State: {state_rate:.0%})"])
    t = Table(tax_data, colWidths=_col_widths([2.5, 2, 2.5]))
    style = _modern_table_style(header_bg=NAVY)
    style.add('ALIGN', (1, 0), (-1, -1), 'RIGHT')
    style.add('FONTNAME', (1, 1), (-1, -1), 'Courier')
    t.setStyle(style)
    elements.append(KeepTogether([
        Spacer(1, 14),
        Paragraph("Tax Impact Summary (Estimate)", styles['SectionHeader']),
        t,
        Spacer(1, 2),
        Paragraph(
            "Simplified estimate only. Premium income typically taxed as STCG. Stock gains depend on holding period. Consult a tax advisor.",
            styles['Footnote']
        ),
    ]))

    for w in warnings_list:
        if "1259" in w.get("type", ""):
            elements.append(KeepTogether([
                Spacer(1, 14),
                Paragraph("Section 1259 Constructive Sale Warning", styles['SectionHeader']),
                Paragraph(w.get("message", ""), styles['BodyText2']),
            ]))
        if "QCC" in w.get("type", ""):
            elements.append(KeepTogether([
                Spacer(1, 14),
                Paragraph("Qualified Covered Call (QCC) Warning", styles['SectionHeader']),
                Paragraph(w.get("message", ""), styles['BodyText2']),
            ]))

    doc.build(elements)
    return buffer.getvalue()
