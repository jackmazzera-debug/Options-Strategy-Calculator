import io
import tempfile
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
import matplotlib.patches as mpatches
import matplotlib.dates as mdates
import matplotlib.ticker as mticker
from datetime import datetime, date
from zoneinfo import ZoneInfo
from reportlab.lib import colors
from reportlab.lib.pagesizes import letter
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.lib.units import inch
from reportlab.platypus import (
    SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle,
    Image, PageBreak, KeepTogether, HRFlowable
)
from reportlab.lib.enums import TA_LEFT, TA_CENTER, TA_RIGHT
from server.services.pdf_generator import _generate_yield_curve_chart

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
ORANGE = '#f59e0b'
PURPLE = '#8b5cf6'
WHITE = '#ffffff'

LAYER_COLORS = ['#3b82f6', '#8b5cf6', '#f59e0b', '#10b981', '#ef4444', '#ec4899']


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
        name='DocTitle', parent=styles['Title'],
        fontSize=22, textColor=colors.HexColor(NAVY),
        spaceAfter=4, fontName='Helvetica-Bold',
    ))
    styles.add(ParagraphStyle(
        name='Subtitle', parent=styles['Normal'],
        fontSize=10, textColor=colors.HexColor(SLATE_600),
        spaceAfter=12,
    ))
    styles.add(ParagraphStyle(
        name='SectionHeader', parent=styles['Heading2'],
        fontSize=13, textColor=colors.HexColor(NAVY),
        spaceBefore=14, spaceAfter=6, fontName='Helvetica-Bold',
    ))
    styles.add(ParagraphStyle(
        name='BodyText2', parent=styles['Normal'],
        fontSize=9, textColor=colors.HexColor(SLATE_600),
        leading=13,
    ))
    styles.add(ParagraphStyle(
        name='Footnote', parent=styles['Normal'],
        fontSize=7.5, textColor=colors.HexColor(SLATE_400),
        leading=10, spaceBefore=2,
    ))
    styles.add(ParagraphStyle(
        name='AppendixTitle', parent=styles['Heading1'],
        fontSize=18, textColor=colors.HexColor(NAVY),
        spaceBefore=0, spaceAfter=8, fontName='Helvetica-Bold',
    ))
    return styles


def _section_divider():
    return HRFlowable(width="100%", thickness=1, color=colors.HexColor(SLATE_200), spaceBefore=6, spaceAfter=10)


def _modern_table_style(header_bg=NAVY):
    return TableStyle([
        ('BACKGROUND', (0, 0), (-1, 0), colors.HexColor(header_bg)),
        ('TEXTCOLOR', (0, 0), (-1, 0), colors.white),
        ('FONTNAME', (0, 0), (-1, 0), 'Helvetica-Bold'),
        ('FONTSIZE', (0, 0), (-1, 0), 8.5),
        ('FONTNAME', (0, 1), (-1, -1), 'Helvetica'),
        ('FONTSIZE', (0, 1), (-1, -1), 8.5),
        ('BOTTOMPADDING', (0, 0), (-1, 0), 8),
        ('TOPPADDING', (0, 0), (-1, 0), 8),
        ('BOTTOMPADDING', (0, 1), (-1, -1), 5),
        ('TOPPADDING', (0, 1), (-1, -1), 5),
        ('ROWBACKGROUNDS', (0, 1), (-1, -1), [colors.white, colors.HexColor(SLATE_50)]),
        ('GRID', (0, 0), (-1, -1), 0.5, colors.HexColor(SLATE_200)),
        ('VALIGN', (0, 0), (-1, -1), 'MIDDLE'),
    ])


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


def _generate_protection_ladder(layers, S, filename):
    plt.rcParams.update({
        'font.family': 'sans-serif',
        'font.sans-serif': ['DejaVu Sans'],
        'font.size': 9,
        'axes.labelsize': 9,
        'axes.titlesize': 12,
    })

    fig, ax = plt.subplots(figsize=(7, 4))
    fig.patch.set_facecolor('white')
    ax.set_facecolor('white')

    exp_dates = []
    for l in layers:
        exp_str = l["expiration"]
        exp_date = datetime.strptime(exp_str, "%Y-%m-%d") if isinstance(exp_str, str) else exp_str
        exp_dates.append(exp_date)

    band_width = 15
    for i, layer in enumerate(layers):
        exp_date = exp_dates[i]
        color = LAYER_COLORS[i % len(LAYER_COLORS)]
        x_pos = float(mdates.date2num(exp_date))

        rect = mpatches.FancyBboxPatch(
            (x_pos - band_width/2, layer["put_strike"]),
            band_width,
            layer["call_strike"] - layer["put_strike"],
            boxstyle="round,pad=0",
            facecolor=color, alpha=0.3, edgecolor=color, linewidth=1.5
        )
        ax.add_patch(rect)

        mid_y = (layer["put_strike"] + layer["call_strike"]) / 2
        put_v = f"\\${int(layer['put_strike']):,}" if float(layer['put_strike']) == int(layer['put_strike']) else f"\\${layer['put_strike']:,.2f}"
        call_v = f"\\${int(layer['call_strike']):,}" if float(layer['call_strike']) == int(layer['call_strike']) else f"\\${layer['call_strike']:,.2f}"
        ax.annotate(
            f"T{layer['tranche_num']}\n{layer['shares_covered']:,} sh\n{put_v} – {call_v}",
            xy=(x_pos, mid_y), fontsize=7.5, ha='center', va='center',
            color=NAVY, fontweight='bold',
        )

    all_puts = [float(l["put_strike"]) for l in layers]
    all_calls = [float(l["call_strike"]) for l in layers]
    y_min = min(all_puts) * 0.95
    y_max = max(all_calls) * 1.05

    x_dates = [float(mdates.date2num(d)) for d in exp_dates]
    x_margin = max((max(x_dates) - min(x_dates)) * 0.15, 30)

    ax.axhline(y=S, color=RED, linewidth=1.5, linestyle='--', alpha=0.7, label=f'Current {_fmt_dollar(S)}')

    ax.set_xlim(min(x_dates) - x_margin, max(x_dates) + x_margin)
    ax.set_ylim(y_min, y_max)

    ax.xaxis.set_major_formatter(mdates.DateFormatter('%b %Y'))
    ax.yaxis.set_major_formatter(mticker.FuncFormatter(lambda x, p: f'${x:,.0f}'))

    for spine in ax.spines.values():
        spine.set_color(SLATE_200)
        spine.set_linewidth(0.5)
    ax.tick_params(colors=SLATE_600, labelsize=8)
    ax.grid(axis='y', alpha=0.3, color=SLATE_200)

    ax.set_xlabel('Expiration Date', fontsize=8.5, color=SLATE_600, labelpad=8)
    ax.set_ylabel('Price Level ($)', fontsize=8.5, color=SLATE_600, labelpad=8)
    ax.set_title('Collar Ladder (Strike Bands by Expiration)', fontsize=11,
                 fontweight='bold', color=NAVY, pad=10)

    ax.legend(loc='upper right', fontsize=7.5, framealpha=0.9)

    fig.subplots_adjust(left=0.12, right=0.95, top=0.90, bottom=0.14)
    fig.savefig(filename, dpi=200, bbox_inches='tight', pad_inches=0.15, facecolor='white')
    plt.close()


def _generate_call_ladder(layers, S, filename):
    plt.rcParams.update({
        'font.family': 'sans-serif',
        'font.sans-serif': ['DejaVu Sans'],
        'font.size': 9,
        'axes.labelsize': 9,
        'axes.titlesize': 12,
    })

    n_layers = len(layers)
    if n_layers == 0:
        fig, ax = plt.subplots(figsize=(7, 3.5))
        ax.text(0.5, 0.5, 'No call layers', ha='center', va='center', transform=ax.transAxes)
        fig.savefig(filename, dpi=200, facecolor='white')
        plt.close()
        return
    fig_h = max(3.5, min(5.5, 3.0 + n_layers * 0.4))
    fig, ax = plt.subplots(figsize=(7, fig_h))
    fig.patch.set_facecolor('white')
    ax.set_facecolor('white')

    exp_dates = []
    for l in layers:
        exp_str = l["expiration"]
        exp_date = datetime.strptime(exp_str, "%Y-%m-%d") if isinstance(exp_str, str) else exp_str
        exp_dates.append(exp_date)

    all_calls = [float(l["call_strike"]) for l in layers]
    y_range = max(all_calls) - min(min(all_calls), S)
    y_pad = max(y_range * 0.12, S * 0.03)
    y_min = min(S, min(all_calls)) - y_pad
    y_max = max(all_calls) + y_pad * 2.5

    x_dates = [float(mdates.date2num(d)) for d in exp_dates]
    x_span = max(x_dates) - min(x_dates) if len(x_dates) > 1 else 60
    x_margin = max(x_span * 0.20, 35)

    marker_size = max(60, min(120, 200 / n_layers))
    ann_fontsize = max(6.0, min(7.5, 8.5 - n_layers * 0.3))

    for i, layer in enumerate(layers):
        exp_date = exp_dates[i]
        color = LAYER_COLORS[i % len(LAYER_COLORS)]
        x_pos = float(mdates.date2num(exp_date))
        strike = float(layer["call_strike"])

        ax.scatter(x_pos, strike, s=marker_size, color=color,
                   edgecolors=color, linewidths=1.5, zorder=5, alpha=0.85)

        call_v = f"{int(strike):,}" if strike == int(strike) else f"{strike:,.2f}"
        prem_v = f"${layer['call_premium_per_share']:,.2f}/sh"
        label = f"L{layer['layer_num']}  K={call_v}\n{layer['shares_covered']:,} sh  {prem_v}"

        offset_y = y_pad * 0.6
        va = 'bottom'
        if strike > S and (strike + offset_y) > y_max * 0.92:
            offset_y = -y_pad * 0.4
            va = 'top'

        ax.annotate(
            label,
            xy=(x_pos, strike),
            xytext=(0, 8 if va == 'bottom' else -8),
            textcoords='offset points',
            fontsize=ann_fontsize, ha='center', va=va,
            color=NAVY, fontweight='bold',
        )

    ax.axhline(y=S, color=RED, linewidth=1.5, linestyle='--', alpha=0.7,
               label=f'Current {_fmt_dollar(S)}')

    ax.set_xlim(min(x_dates) - x_margin, max(x_dates) + x_margin)
    ax.set_ylim(y_min, y_max)

    ax.xaxis.set_major_formatter(mdates.DateFormatter('%b %Y'))
    ax.yaxis.set_major_formatter(mticker.FuncFormatter(lambda x, p: f'${x:,.0f}'))

    for spine in ax.spines.values():
        spine.set_color(SLATE_200)
        spine.set_linewidth(0.5)
    ax.tick_params(colors=SLATE_600, labelsize=8)
    ax.grid(axis='y', alpha=0.3, color=SLATE_200)

    ax.set_xlabel('Expiration Date', fontsize=8.5, color=SLATE_600, labelpad=8)
    ax.set_ylabel('Price Level ($)', fontsize=8.5, color=SLATE_600, labelpad=8)
    ax.set_title('Call Ladder (Call Strikes by Expiration)', fontsize=11,
                 fontweight='bold', color=NAVY, pad=10)

    ax.legend(loc='upper right', fontsize=7.5, framealpha=0.9)

    bot_margin = max(0.14, 0.10 + n_layers * 0.01)
    fig.subplots_adjust(left=0.12, right=0.95, top=0.90, bottom=bot_margin)
    fig.savefig(filename, dpi=200, bbox_inches='tight', pad_inches=0.15, facecolor='white')
    plt.close()


def _validate_sequential_pdf(position, layers, program_metrics, horizon_scenarios, horizon_probs, **kwargs):
    errors = []

    total_shares = position.get("shares", 0)
    total_covered = sum(l["shares_covered"] for l in layers)
    if total_covered > total_shares:
        errors.append(f"Total covered shares ({total_covered:,}) exceeds total shares ({total_shares:,})")

    for layer in layers:
        if not (layer.get("put_strike") and layer.get("call_strike") and layer.get("expiration")):
            errors.append(f"Tranche {layer['tranche_num']}: missing call/put with same expiry")

    sum_layer_prem = sum(l["net_premium"] for l in layers)
    if abs(sum_layer_prem - program_metrics.get("total_net_premium", 0)) > 1.0:
        errors.append(f"Net premium mismatch: layers sum {sum_layer_prem:.2f} vs program {program_metrics['total_net_premium']:.2f}")

    from server.services.sequential_compute import _layer_intrinsic_payoff
    for horizon_key, rows in horizon_scenarios.items():
        expired_layers = [l for l in layers if l["expiration"] <= horizon_key]
        for row in rows:
            live_mtm = row.get("live_option_mtm", 0.0)
            expected = row["stock_pnl"] + row["premium_received"] + row["options_payoff"] + live_mtm
            if abs(row["total_pnl"] - expected) > 1.0:
                errors.append(f"Scenario at {horizon_key} price ${row['price']:.0f}: total {row['total_pnl']:.2f} != {expected:.2f}")

            expected_intrinsic = sum(_layer_intrinsic_payoff(row["price"], l) for l in expired_layers)
            if abs(row["options_payoff"] - expected_intrinsic) > 1.0:
                errors.append(
                    f"Intrinsic mismatch at {horizon_key} ST=${row['price']:.0f}: "
                    f"options_payoff={row['options_payoff']:.2f} vs intrinsic={expected_intrinsic:.2f}"
                )

    for horizon_key, zones in horizon_probs.items():
        total = sum(z["probability"] for z in zones)
        if abs(total - 1.0) > 0.001:
            errors.append(f"Probability at {horizon_key}: sum {total:.4f} != 1.0")

    return errors


def _validate_sequential_call_pdf(position, layers, program_metrics, horizon_scenarios, horizon_probs, **kwargs):
    errors = []

    total_shares = position.get("shares", 0)
    total_covered = sum(l["shares_covered"] for l in layers)
    if total_covered > total_shares:
        errors.append(f"Total covered shares ({total_covered:,}) exceeds total shares ({total_shares:,})")

    for layer in layers:
        if not (layer.get("call_strike") and layer.get("expiration")):
            errors.append(f"Layer {layer['layer_num']}: missing call strike or expiry")

    sum_layer_prem = sum(l["net_premium"] for l in layers)
    if abs(sum_layer_prem - program_metrics.get("total_net_premium", 0)) > 1.0:
        errors.append(f"Net premium mismatch: layers sum {sum_layer_prem:.2f} vs program {program_metrics['total_net_premium']:.2f}")

    from server.services.sequential_compute import _call_layer_intrinsic_payoff
    for horizon_key, rows in horizon_scenarios.items():
        expired_layers = [l for l in layers if l["expiration"] <= horizon_key]
        for row in rows:
            live_mtm = row.get("live_option_mtm", 0.0)
            expected = row["stock_pnl"] + row["premium_received"] + row["options_payoff"] + live_mtm
            if abs(row["total_pnl"] - expected) > 1.0:
                errors.append(f"Scenario at {horizon_key} price ${row['price']:.0f}: total {row['total_pnl']:.2f} != {expected:.2f}")

            expected_intrinsic = sum(_call_layer_intrinsic_payoff(row["price"], l) for l in expired_layers)
            if abs(row["options_payoff"] - expected_intrinsic) > 1.0:
                errors.append(
                    f"Intrinsic mismatch at {horizon_key} ST=${row['price']:.0f}: "
                    f"options_payoff={row['options_payoff']:.2f} vs intrinsic={expected_intrinsic:.2f}"
                )

    for horizon_key, zones in horizon_probs.items():
        total = sum(z["probability"] for z in zones)
        if abs(total - 1.0) > 0.001:
            errors.append(f"Probability at {horizon_key}: sum {total:.4f} != 1.0")

    return errors


def _build_position_header(elements, styles, position, now_local, title_text, subtitle_strategy):
    ticker = position.get("ticker", "")
    elements.append(Paragraph(title_text, styles['DocTitle']))
    client_name = position.get("client_name")
    if client_name:
        elements.append(Paragraph(f"Prepared for {client_name}", styles['Subtitle']))
    elements.append(Paragraph(
        f"{ticker} — {subtitle_strategy} | Generated {now_local.strftime('%B %d, %Y at %I:%M %p %Z')}",
        styles['Subtitle']
    ))
    elements.append(_section_divider())

    elements.append(Paragraph("Underlying Position Details", styles['SectionHeader']))
    shares_val = position.get("shares", 0)
    cost_basis_per = position.get("cost_basis", 0)
    spot_per = position.get("spot_price", 0)
    agg_cost = cost_basis_per * shares_val if cost_basis_per is not None and shares_val else 0
    agg_current = spot_per * shares_val if spot_per and shares_val else 0
    underlying_data = [
        ["Ticker", position.get("ticker", "N/A")],
        ["Shares Held", f"{shares_val:,}"],
        ["Position Value", f"{_fmt_dollar(agg_current)} ({_fmt_dollar(spot_per)}/share)"],
        ["Cost Basis", f"{_fmt_dollar(agg_cost)} ({_fmt_dollar(cost_basis_per)}/share)"],
        ["Dividend Yield", _fmt_pct(position.get("dividend_yield", 0))],
    ]
    t = Table(underlying_data, colWidths=[2.2*inch, 3.3*inch])
    t.setStyle(_kv_table_style())
    elements.append(t)
    elements.append(Spacer(1, 10))


def _build_appendix(elements, styles, layers, greeks_data, curve_data, warnings_list, position, now_local, is_collar=True):
    elements.append(PageBreak())
    elements.append(Paragraph("Appendix", styles['AppendixTitle']))
    elements.append(_section_divider())

    if is_collar:
        elements.append(Paragraph("Strategy Legs (Grouped by Tranche)", styles['SectionHeader']))
        for layer in layers:
            elements.append(Spacer(1, 4))
            elements.append(Paragraph(
                f"<b>Tranche {layer['tranche_num']}: Expiration {layer['expiration']}</b> — {layer['shares_covered']:,} shares covered",
                styles['BodyText2']
            ))
            leg_header = ["Type", "Side", "Strike", "Contracts", "Premium", "IV"]
            leg_rows = [leg_header]
            leg_rows.append([
                "Call", "Short",
                _fmt_dollar(layer["call_strike"]),
                str(layer["call_contracts"]),
                _fmt_premium(layer['call_premium_per_share']) + "/sh",
                _fmt_pct(layer["call_iv"]),
            ])
            leg_rows.append([
                "Put", "Long",
                _fmt_dollar(layer["put_strike"]),
                str(layer["put_contracts"]),
                _fmt_premium(layer['put_premium_per_share']) + "/sh",
                _fmt_pct(layer["put_iv"]),
            ])
            t = Table(leg_rows, colWidths=[0.7*inch, 0.6*inch, 0.9*inch, 0.8*inch, 1.0*inch, 0.7*inch])
            style = _modern_table_style(header_bg=SLATE_800)
            style.add('ALIGN', (2, 0), (-1, -1), 'RIGHT')
            style.add('FONTNAME', (2, 1), (-1, -1), 'Courier')
            t.setStyle(style)
            elements.append(t)
    else:
        elements.append(Paragraph("Call Legs (Grouped by Layer)", styles['SectionHeader']))
        for layer in layers:
            elements.append(Spacer(1, 4))
            elements.append(Paragraph(
                f"<b>Layer {layer['layer_num']}: Expiration {layer['expiration']}</b> — {layer['shares_covered']:,} shares covered",
                styles['BodyText2']
            ))
            leg_header = ["Type", "Side", "Strike", "Contracts", "Premium", "IV"]
            leg_rows = [leg_header]
            leg_rows.append([
                "Call", "Short",
                _fmt_dollar(layer["call_strike"]),
                str(layer["call_contracts"]),
                _fmt_premium(layer['call_premium_per_share']) + "/sh",
                _fmt_pct(layer["call_iv"]),
            ])
            t = Table(leg_rows, colWidths=[0.7*inch, 0.6*inch, 0.9*inch, 0.8*inch, 1.0*inch, 0.7*inch])
            style = _modern_table_style(header_bg=SLATE_800)
            style.add('ALIGN', (2, 0), (-1, -1), 'RIGHT')
            style.add('FONTNAME', (2, 1), (-1, -1), 'Courier')
            t.setStyle(style)
            elements.append(t)

    if greeks_data:
        elements.append(Spacer(1, 14))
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
        t = Table(greek_rows, colWidths=[2.2*inch, 1*inch, 1*inch, 1*inch, 1*inch])
        style = _modern_table_style(header_bg=SLATE_800)
        style.add('ALIGN', (1, 0), (-1, -1), 'RIGHT')
        style.add('FONTNAME', (1, 1), (-1, -1), 'Courier')
        t.setStyle(style)
        elements.append(t)
        elements.append(Spacer(1, 2))
        elements.append(Paragraph(
            "Greeks are current exposure across all open legs, not horizon-specific. "
            "Vega is per 1% change in implied volatility.",
            styles['Footnote']
        ))

    if curve_data and curve_data.get("rates"):
        curve_file = tempfile.NamedTemporaryFile(suffix='.png', delete=False)
        _generate_yield_curve_chart(curve_data, curve_file.name)
        yield_curve_block = KeepTogether([
            Spacer(1, 14),
            Paragraph("Yield Curve Used", styles['SectionHeader']),
            Image(curve_file.name, width=5.5*inch, height=2.6*inch),
        ])
        elements.append(yield_curve_block)

    elements.append(Spacer(1, 14))
    elements.append(Paragraph("Data Sources & Methodology", styles['SectionHeader']))
    strategy_label = "Sequential collar overlays" if is_collar else "Sequential covered call overlays"
    elements.append(Paragraph(
        f"Market data sourced from {position.get('data_source', 'Yahoo Finance')} as of "
        f"{now_local.strftime('%B %d, %Y')}. "
        f"Options pricing uses Black-Scholes model with continuous dividend yield. "
        f"Greeks computed at valuation time. "
        f"{strategy_label} are evaluated at multiple expirations. "
        f"Risk-free rates interpolated from Treasury yield curve ({curve_data.get('source', 'N/A') if curve_data else 'N/A'}). "
        f"All computations maintain full floating-point precision internally; displayed values are rounded for presentation.",
        styles['BodyText2']
    ))

    for w in warnings_list:
        if "1259" in w.get("type", ""):
            elements.append(Spacer(1, 14))
            elements.append(Paragraph("Section 1259 Constructive Sale Warning", styles['SectionHeader']))
            elements.append(Paragraph(w.get("message", ""), styles['BodyText2']))
        if "QCC" in w.get("type", ""):
            elements.append(Spacer(1, 14))
            elements.append(Paragraph("Qualified Covered Call (QCC) Warning", styles['SectionHeader']))
            elements.append(Paragraph(w.get("message", ""), styles['BodyText2']))
        if "layer_mismatch" in w.get("type", ""):
            elements.append(Spacer(1, 14))
            warn_label = "Tranche Contract Mismatch Warning" if is_collar else "Layer Contract Mismatch Warning"
            elements.append(Paragraph(warn_label, styles['SectionHeader']))
            elements.append(Paragraph(w.get("message", ""), styles['BodyText2']))


PROB_ZONE_COLORS = ['#1e40af', '#3b82f6', '#60a5fa', '#93c5fd', '#bfdbfe', '#dbeafe']


def _generate_probability_chart(zones, horizon_label, filename):
    plt.rcParams.update({
        'font.family': 'sans-serif',
        'font.sans-serif': ['DejaVu Sans'],
        'font.size': 9,
    })

    n = len(zones)
    fig_h = max(1.8, 0.5 + n * 0.45)
    fig, ax = plt.subplots(figsize=(6.5, fig_h))
    fig.patch.set_facecolor('white')
    ax.set_facecolor('white')

    zone_labels = [z["zone"] for z in reversed(zones)]
    probs = [z["probability"] for z in reversed(zones)]

    bar_colors = []
    for i in range(n):
        bar_colors.append(PROB_ZONE_COLORS[i % len(PROB_ZONE_COLORS)])
    bar_colors = list(reversed(bar_colors))

    bars = ax.barh(range(n), probs, color=bar_colors, edgecolor='white', linewidth=0.5, height=0.6)

    for i, (bar, prob) in enumerate(zip(bars, probs)):
        pct_text = f"{prob:.1%}"
        if prob >= 0.08:
            ax.text(bar.get_width() - 0.005, bar.get_y() + bar.get_height() / 2,
                    pct_text, ha='right', va='center', fontsize=8.5,
                    fontweight='bold', color='white')
        else:
            ax.text(bar.get_width() + 0.005, bar.get_y() + bar.get_height() / 2,
                    pct_text, ha='left', va='center', fontsize=8.5,
                    fontweight='bold', color=NAVY)

    ax.set_yticks(range(n))
    ax.set_yticklabels(zone_labels, fontsize=8.5, color=SLATE_600)
    ax.set_xlim(0, max(probs) * 1.15 if probs else 1.0)
    ax.xaxis.set_major_formatter(mticker.FuncFormatter(lambda x, p: f'{x:.0%}'))

    for spine in ['top', 'right', 'bottom']:
        ax.spines[spine].set_visible(False)
    ax.spines['left'].set_color(SLATE_200)
    ax.spines['left'].set_linewidth(0.5)
    ax.tick_params(axis='x', colors=SLATE_400, labelsize=7.5)
    ax.tick_params(axis='y', length=0)
    ax.grid(axis='x', alpha=0.2, color=SLATE_200)

    ax.set_title(f'Probability Distribution — {horizon_label}', fontsize=10,
                 fontweight='bold', color=NAVY, pad=8)

    fig.subplots_adjust(left=0.30, right=0.95, top=0.85, bottom=0.10)
    fig.savefig(filename, dpi=200, bbox_inches='tight', pad_inches=0.1, facecolor='white')
    plt.close()


def _build_compact_probability(elements, styles, horizon_probabilities, sorted_horizons, include_chart=False):
    elements.append(PageBreak())
    elements.append(Paragraph("Probability Analysis", styles['SectionHeader']))
    elements.append(Paragraph(
        "Estimated probability of the stock landing in each price zone at expiration, "
        "based on a lognormal distribution using average implied volatility.",
        styles['BodyText2']
    ))
    elements.append(Spacer(1, 6))

    for horizon in sorted_horizons:
        zones = horizon_probabilities.get(horizon, [])
        if not zones:
            continue

        if include_chart:
            chart_file = tempfile.NamedTemporaryFile(suffix='.png', delete=False)
            _generate_probability_chart(zones, horizon, chart_file.name)
            n_zones = len(zones)
            chart_h = max(1.4, 0.4 + n_zones * 0.35)
            elements.append(Image(chart_file.name, width=6.0*inch, height=chart_h*inch))
            elements.append(Spacer(1, 8))

        elements.append(Paragraph(f"At {horizon}", styles['SectionHeader']))

        prob_header = ["Price Zone", "Probability"]
        prob_rows = [prob_header]
        for pz in zones:
            prob_rows.append([pz["zone"], f"{pz['probability']:.1%}"])
        t = Table(prob_rows, colWidths=[3.4*inch, 2.8*inch])
        style = _modern_table_style(header_bg=NAVY)
        style.add('ALIGN', (1, 0), (1, -1), 'RIGHT')
        t.setStyle(style)
        elements.append(t)
        elements.append(Spacer(1, 6))

    elements.append(Paragraph(
        "Zones sum to 100%. Actual outcomes may differ from model estimates.",
        styles['Footnote']
    ))


def generate_sequential_pdf(result: dict) -> bytes:
    styles = _create_styles()
    buffer = io.BytesIO()
    doc = SimpleDocTemplate(
        buffer, pagesize=letter,
        leftMargin=0.75*inch, rightMargin=0.75*inch,
        topMargin=0.6*inch, bottomMargin=0.6*inch,
    )
    elements = []

    position = result.get("position", {})
    layers = result.get("layers", [])
    program_metrics = result.get("program_metrics", {})
    horizon_scenarios = result.get("horizon_scenarios", {})
    horizon_probabilities = result.get("horizon_probabilities", {})
    greeks_data = result.get("greeks", [])
    warnings_list = result.get("warnings", [])
    curve_data = result.get("curve_data", {})
    settings = result.get("settings", {})
    tz = ZoneInfo(settings.get("timezone", "America/Los_Angeles"))
    now_local = datetime.now(tz)

    validation_errors = _validate_sequential_pdf(
        position, layers, program_metrics, horizon_scenarios, horizon_probabilities,
    )
    if validation_errors:
        import logging
        logger = logging.getLogger(__name__)
        for err in validation_errors:
            logger.error(f"Sequential PDF validation: {err}")
        raise ValueError(f"Sequential PDF validation failed: {'; '.join(validation_errors)}")

    _build_position_header(elements, styles, position, now_local,
                           "Sequential Collar Overlay Analysis", "Sequential Collar Overlay")

    pm = program_metrics
    elements.append(Paragraph("Program Summary Metrics", styles['SectionHeader']))
    pm_data = [
        ["Total Net Premium", _fmt_dollar(pm.get("total_net_premium"))],
        ["Number of Tranches", str(pm.get("num_tranches", 0))],
        ["Coverage Ratio", _fmt_pct(pm.get("coverage_ratio"))],
        ["Earliest Expiration", pm.get("earliest_expiration", "N/A")],
        ["Latest Expiration", pm.get("latest_expiration", "N/A")],
        ["Lowest Floor", _fmt_dollar(pm.get("lowest_floor"))],
        ["Highest Floor", _fmt_dollar(pm.get("highest_floor"))],
        ["Lowest Cap", _fmt_dollar(pm.get("lowest_cap"))],
        ["Highest Cap", _fmt_dollar(pm.get("highest_cap"))],
    ]
    t = Table(pm_data, colWidths=[2.2*inch, 3.3*inch])
    t.setStyle(_kv_table_style())
    elements.append(t)
    elements.append(Spacer(1, 10))

    elements.append(PageBreak())

    ladder_file = tempfile.NamedTemporaryFile(suffix='.png', delete=False)
    _generate_protection_ladder(layers, position.get("spot_price", 100), ladder_file.name)
    elements.append(Paragraph("Collar Ladder", styles['SectionHeader']))
    elements.append(Image(ladder_file.name, width=6.5*inch, height=3.8*inch))
    elements.append(Spacer(1, 4))
    elements.append(Paragraph(
        "Each band shows the floor (put strike) to cap (call strike) protection range for that tranche at its expiration. "
        "Dashed red line indicates current spot price.",
        styles['Footnote']
    ))
    elements.append(Spacer(1, 10))

    elements.append(Paragraph("Tranche Schedule", styles['SectionHeader']))
    layer_header = ["Tranche", "Expiry", "Shares", "Put K", "Call K", "Net Prem", "Prem/sh"]
    layer_rows = [layer_header]
    for l in layers:
        layer_rows.append([
            str(l["tranche_num"]),
            l["expiration"],
            f"{l['shares_covered']:,}",
            _fmt_dollar(l["put_strike"]),
            _fmt_dollar(l["call_strike"]),
            _fmt_dollar(l["net_premium"]),
            _fmt_premium(l['net_premium_per_share']),
        ])
    col_w = [0.7*inch, 1.0*inch, 0.9*inch, 0.9*inch, 0.9*inch, 1.1*inch, 1.0*inch]
    t = Table(layer_rows, colWidths=col_w)
    style = _modern_table_style(header_bg=NAVY)
    style.add('ALIGN', (2, 0), (-1, -1), 'RIGHT')
    style.add('FONTSIZE', (0, 0), (-1, -1), 8.5)
    style.add('FONTNAME', (2, 1), (-1, -1), 'Courier')
    t.setStyle(style)
    elements.append(t)

    sorted_horizons = sorted(horizon_probabilities.keys())
    _build_compact_probability(elements, styles, horizon_probabilities, sorted_horizons, include_chart=False)

    _build_appendix(elements, styles, layers, greeks_data, curve_data, warnings_list, position, now_local, is_collar=True)

    doc.build(elements)
    return buffer.getvalue()


def generate_sequential_call_pdf(result: dict) -> bytes:
    styles = _create_styles()
    buffer = io.BytesIO()
    doc = SimpleDocTemplate(
        buffer, pagesize=letter,
        leftMargin=0.75*inch, rightMargin=0.75*inch,
        topMargin=0.6*inch, bottomMargin=0.6*inch,
    )
    elements = []

    position = result.get("position", {})
    layers = result.get("call_layers", [])
    program_metrics = result.get("call_program_metrics", {})
    income_rolloff = result.get("income_rolloff", [])
    horizon_scenarios = result.get("call_horizon_scenarios", {})
    path_summary = result.get("call_path_summary", [])
    horizon_probabilities = result.get("call_horizon_probabilities", {})
    greeks_data = result.get("greeks", [])
    warnings_list = result.get("warnings", [])
    curve_data = result.get("curve_data", {})
    strategy_type = result.get("strategy_type", "Sequential Covered Call")
    settings = result.get("settings", {})
    tz = ZoneInfo(settings.get("timezone", "America/Los_Angeles"))
    now_local = datetime.now(tz)

    validation_errors = _validate_sequential_call_pdf(
        position, layers, program_metrics, horizon_scenarios, horizon_probabilities,
        path_summary=path_summary
    )
    if validation_errors:
        import logging
        logger = logging.getLogger(__name__)
        for err in validation_errors:
            logger.error(f"Sequential Call PDF validation: {err}")
        raise ValueError(f"Sequential Call PDF validation failed: {'; '.join(validation_errors)}")

    _build_position_header(elements, styles, position, now_local,
                           f"{strategy_type} Analysis", strategy_type)

    pm = program_metrics
    elements.append(Paragraph("Program Summary Metrics", styles['SectionHeader']))
    pm_data = [
        ["Total Premium Income", _fmt_dollar(pm.get("total_net_premium"))],
        ["Number of Layers", str(pm.get("num_layers", 0))],
        ["Coverage Ratio", _fmt_pct(pm.get("coverage_ratio"))],
        ["Earliest Expiration", pm.get("earliest_expiration", "N/A")],
        ["Latest Expiration", pm.get("latest_expiration", "N/A")],
        ["Lowest Cap (Strike)", _fmt_dollar(pm.get("lowest_cap"))],
        ["Highest Cap (Strike)", _fmt_dollar(pm.get("highest_cap"))],
    ]
    t = Table(pm_data, colWidths=[2.2*inch, 3.3*inch])
    t.setStyle(_kv_table_style())
    elements.append(t)
    elements.append(Spacer(1, 10))

    elements.append(Paragraph("Call Schedule", styles['SectionHeader']))
    layer_header = ["Layer", "Expiry", "Shares", "Call K", "Premium", "Prem/sh", "Call IV"]
    layer_rows = [layer_header]
    for l in layers:
        layer_rows.append([
            str(l["layer_num"]),
            l["expiration"],
            f"{l['shares_covered']:,}",
            _fmt_dollar(l["call_strike"]),
            _fmt_dollar(l["net_premium"]),
            _fmt_premium(l['call_premium_per_share']),
            _fmt_pct(l["call_iv"]),
        ])
    col_w = [0.45*inch, 0.9*inch, 0.7*inch, 0.8*inch, 0.85*inch, 0.75*inch, 0.6*inch]
    t = Table(layer_rows, colWidths=col_w)
    style = _modern_table_style(header_bg=NAVY)
    style.add('ALIGN', (2, 0), (-1, -1), 'RIGHT')
    style.add('FONTSIZE', (0, 0), (-1, -1), 7.5)
    style.add('FONTNAME', (2, 1), (-1, -1), 'Courier')
    t.setStyle(style)
    elements.append(t)

    elements.append(PageBreak())

    ladder_file = tempfile.NamedTemporaryFile(suffix='.png', delete=False)
    _generate_call_ladder(layers, position.get("spot_price", 100), ladder_file.name)
    elements.append(Paragraph("Call Ladder", styles['SectionHeader']))
    elements.append(Image(ladder_file.name, width=6.5*inch, height=3.8*inch))
    elements.append(Spacer(1, 4))
    elements.append(Paragraph(
        "Each dot marks the call strike for that layer at its expiration. "
        "Premium income is received upfront. Dashed red line indicates current spot price.",
        styles['Footnote']
    ))

    elements.append(PageBreak())

    if income_rolloff:
        elements.append(Paragraph("Program Evolution by Expiration", styles['SectionHeader']))
        elements.append(Paragraph(
            "How premium is collected and upside reopens as each call layer expires. "
            "Shares that are no longer covered by calls regain full upside participation.",
            styles['BodyText2']
        ))
        elements.append(Spacer(1, 6))

        evo_header = [
            "Expiration", "Shares\nExpiring", "Premium\nCollected", "Cumul.\nPremium",
            "Covered\nAfter", "Uncovered\nAfter", "% Still\nCovered",
            "Cap Range\nAfter"
        ]
        evo_rows = [evo_header]
        for ir in income_rolloff:
            evo_rows.append([
                ir["expiration"],
                f"{ir['shares_expiring']:,}",
                _fmt_dollar(ir["premium_at_horizon"]),
                _fmt_dollar(ir["cumulative_premium"]),
                f"{ir['shares_covered_after']:,}",
                f"{ir['shares_uncovered_after']:,}",
                f"{ir['pct_covered_after']:.0%}",
                ir["active_cap_range"],
            ])
        t = Table(evo_rows, colWidths=[0.8*inch, 0.65*inch, 0.8*inch, 0.8*inch, 0.7*inch, 0.7*inch, 0.6*inch, 1.1*inch])
        style = _modern_table_style(header_bg=NAVY)
        style.add('ALIGN', (1, 0), (-1, -1), 'RIGHT')
        style.add('FONTSIZE', (0, 0), (-1, -1), 7)
        style.add('FONTNAME', (1, 1), (6, -1), 'Courier')
        t.setStyle(style)
        elements.append(t)
        elements.append(Spacer(1, 12))

    if path_summary:
        sorted_horizons = sorted(horizon_scenarios.keys())
        t1 = sorted_horizons[0] if sorted_horizons else "N/A"
        elements.append(Paragraph(f"Call-Away Map After First Expiration ({t1})", styles['SectionHeader']))
        elements.append(Paragraph(
            "If the stock is above the first layer's call strike at expiration, those shares are called away. "
            "The table below shows how the remaining program is affected.",
            styles['BodyText2']
        ))
        elements.append(Spacer(1, 6))

        path_header = [
            "Price Zone\nat First Expiry",
            "First Layer\nOutcome",
            "Shares\nRemaining",
            "Still\nCovered",
            "Now\nUncovered",
            "Remaining\nCap Range",
        ]
        num_style = ParagraphStyle('PathNumCall', fontName='Courier', fontSize=7.5, leading=9, alignment=2)
        path_rows: list = [path_header]
        for ps in path_summary:
            path_rows.append([
                ps["zone"],
                Paragraph(ps["outcome"], ParagraphStyle('PathOutcomeCall', parent=styles['Normal'], fontSize=7, leading=9)),
                Paragraph(f"{ps['shares_remaining']:,}", num_style),
                Paragraph(f"{ps['shares_covered']:,}", num_style),
                Paragraph(f"{ps['shares_uncovered']:,}", num_style),
                ps["cap_range"],
            ])
        t = Table(path_rows, colWidths=[0.9*inch, 1.5*inch, 0.7*inch, 0.7*inch, 0.75*inch, 1.1*inch])
        style = _modern_table_style(header_bg=NAVY)
        style.add('FONTSIZE', (0, 0), (-1, -1), 7.5)
        style.add('FONTSIZE', (0, 0), (-1, 0), 7)
        style.add('ALIGN', (2, 0), (5, 0), 'CENTER')
        style.add('VALIGN', (0, 0), (-1, -1), 'TOP')
        t.setStyle(style)
        elements.append(t)
        elements.append(Spacer(1, 4))
        elements.append(Paragraph(
            "Assumes physical settlement at expiration. Shares above the call strike are called away.",
            styles['Footnote']
        ))

    sorted_horizons = sorted(horizon_probabilities.keys())
    _build_compact_probability(elements, styles, horizon_probabilities, sorted_horizons)

    _build_appendix(elements, styles, layers, greeks_data, curve_data, warnings_list, position, now_local, is_collar=False)

    doc.build(elements)
    return buffer.getvalue()
