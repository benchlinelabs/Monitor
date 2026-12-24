"""Exportación corporativa de Benchline Monitor (KLION / IncliNalysis / ASTM D6230):
- 3 plantillas PDF (Boletín Integral de Auscultación KLION 2 págs, Informe Inclinométrico IncliNalysis 4 paneles, Resumen TARP)
- Libro Excel (.xlsx) de 5 hojas con fórmulas vivas (Resumen TARP, Inclinómetros ASTM D6230 con fórmulas A0/A180 & Checksum,
  Piezómetros VW, Asentamientos Asaoka, Lluvia Antecedente)."""

from __future__ import annotations

import base64
import io
from datetime import datetime
from typing import Any

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
from fpdf import FPDF, XPos, YPos
from openpyxl import Workbook
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter

from geomoni import __version__


def _s(text: Any) -> str:
    txt = str(text or "")
    for a, b in [
        ("—", "-"), ("–", "-"), ("·", "|"), ("≥", ">="), ("≤", "<="), ("°", " deg"),
        ("α", "alpha"), ("β", "beta"), ("Δ", "d"), ("Σ", "Sum"), ("∞", "inf"),
        ("²", "2"), ("³", "3"), ("×", "x"), ("±", "+/-"), ("→", "->"), ("≈", "~"),
    ]:
        txt = txt.replace(a, b)
    return txt.encode("latin-1", errors="replace").decode("latin-1")


def _b64_to_bytes(data_uri: str | None) -> bytes | None:
    if not data_uri:
        return None
    raw = data_uri.split(",", 1)[1] if "," in data_uri else data_uri
    try:
        return base64.b64decode(raw)
    except Exception:
        return None


def _fig_inclinometer_4panel(inc: dict[str, Any]) -> bytes:
    """Genera lámina clásica IncliNalysis / KLION de 4 paneles: Acumulado A, Incremental A, Checksum A (±50) y Polar."""
    fig, axes = plt.subplots(1, 4, figsize=(7.65, 3.0), dpi=220, gridspec_kw={"width_ratios": [1.15, 1.0, 0.95, 1.05]})
    epochs = inc.get("epochs") or []
    colors = ["#94a3b8", "#38bdf8", "#0284c7", "#0f766e", "#d97706", "#be123c"]

    ax_cum, ax_inc, ax_chk, ax_pol = axes
    for i, ep in enumerate(epochs):
        prof = ep.get("profile") or []
        if not prof:
            continue
        zs = [p["depth_m"] for p in prof]
        ca = [p["cum_a_mm"] for p in prof]
        ia = [p["inc_a_mm"] for p in prof]
        chka = [p["checksum_a"] for p in prof]
        c = colors[i % len(colors)]
        lw = 2.0 if i == len(epochs) - 1 else 1.05
        lbl = ep["date"][5:]
        ax_cum.plot(ca, zs, color=c, linewidth=lw, label=lbl)
        ax_inc.plot(ia, zs, color=c, linewidth=lw)
        ax_chk.plot(chka, zs, color=c, linewidth=lw * 0.9)

    for ax in (ax_cum, ax_inc, ax_chk):
        ax.invert_yaxis()
        ax.grid(True, linestyle=":", alpha=0.45)
        ax.tick_params(labelsize=6.5)

    ax_cum.set_title("Acumulado A (mm)", fontsize=7.6, fontweight="bold")
    ax_cum.set_xlabel("Despl. A (mm)", fontsize=6.8)
    ax_cum.set_ylabel("Profundidad (m)", fontsize=7.2)
    ax_cum.legend(fontsize=5.5, loc="lower right", ncol=1)

    ax_inc.set_title("Incremental A (mm)", fontsize=7.6, fontweight="bold")
    ax_inc.set_xlabel("dA / 0.5m (mm)", fontsize=6.8)

    lim = float((epochs[-1].get("checksum_qc") or {}).get("limit", 50.0)) if epochs else 50.0
    ax_chk.axvline(lim, color="#dc2626", linestyle="--", linewidth=0.9)
    ax_chk.axvline(-lim, color="#dc2626", linestyle="--", linewidth=0.9)
    ax_chk.set_title("Checksum A0+A180", fontsize=7.6, fontweight="bold")
    ax_chk.set_xlabel("Unidades (+/-50)", fontsize=6.8)

    # Panel 4: Vector Polar (A vs B en cabeza por campaña)
    top_a = [ep["top_cum_a_mm"] for ep in epochs]
    top_b = [ep["top_cum_b_mm"] for ep in epochs]
    ax_pol.plot(top_b, top_a, "o-", color="#0f766e", markersize=3.5, linewidth=1.6)
    if top_a:
        ax_pol.plot([top_b[-1]], [top_a[-1]], "o", color="#be123c", markersize=5.5)
    ax_pol.axhline(0, color="#94a3b8", linewidth=0.7)
    ax_pol.axvline(0, color="#94a3b8", linewidth=0.7)
    ax_pol.set_title("Trayectoria Polar (A-B)", fontsize=7.6, fontweight="bold")
    ax_pol.set_xlabel("Eje B (mm)", fontsize=6.8)
    ax_pol.set_ylabel("Eje A (mm)", fontsize=6.8)
    ax_pol.grid(True, linestyle=":", alpha=0.45)
    ax_pol.tick_params(labelsize=6.5)

    fig.tight_layout(pad=0.75)
    buf = io.BytesIO()
    fig.savefig(buf, format="png", dpi=220)
    plt.close(fig)
    return buf.getvalue()


def _fig_pz_and_settle(pz_res: dict[str, Any], set_res: dict[str, Any]) -> bytes:
    """Gráfica dual: Piezómetros VW + Lluvia diaria (izq) y Asentamientos S(t) + Asaoka (der)."""
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(7.65, 2.85), dpi=220)
    pzs = pz_res.get("piezometers") or []
    rain = pz_res.get("rainfall") or []
    colors = ["#0284c7", "#0f766e", "#7c3aed", "#b45309"]

    if rain:
        ax1_r = ax1.twinx()
        xs_r = list(range(len(rain)))
        ax1_r.bar(xs_r, [r["rain_mm"] for r in rain], color="#93c5fd", alpha=0.42, width=0.55)
        ax1_r.set_ylabel("Lluvia (mm)", fontsize=7, color="#2563eb")
        ax1_r.invert_yaxis()
        ax1_r.tick_params(labelsize=6.4, colors="#2563eb")

    for i, pz in enumerate(pzs[:3]):
        ser = pz.get("series") or []
        xs = list(range(len(ser)))
        ax1.plot(xs, [s["u_kpa"] for s in ser], "o-", color=colors[i % len(colors)], markersize=3.2, linewidth=1.6, label=pz["id"])
        if i == 0 and ser:
            step = max(1, len(ser) // 5)
            ax1.set_xticks(xs[::step])
            ax1.set_xticklabels([ser[k]["date"][5:] for k in xs[::step]], fontsize=6.4)
    ax1.set_ylabel("Presion de poros u (kPa)", fontsize=7.5)
    ax1.set_title("Hidrograma Piezometros VW y Lluvia", fontsize=8.1, fontweight="bold")
    ax1.grid(True, linestyle=":", alpha=0.45)
    ax1.legend(fontsize=6.6, loc="upper left")
    ax1.tick_params(labelsize=6.8)

    sens = set_res.get("sensors") or []
    for i, sn in enumerate(sens[:3]):
        ser = sn.get("series") or []
        ax2.plot([s["days"] for s in ser], [s["settlement_mm"] for s in ser], "o-",
                 color=colors[(i + 1) % len(colors)], markersize=3.2, linewidth=1.6, label=sn["id"])
    if sens and (sens[0].get("asaoka") or {}).get("valid"):
        s_inf = sens[0]["asaoka"]["s_inf_mm"]
        ax2.axhline(s_inf, color="#be123c", linestyle="--", linewidth=1.1, label=f"Asaoka Sinf={s_inf:.1f} mm")
    ax2.invert_yaxis()
    ax2.set_xlabel("Tiempo transcurrido (dias)", fontsize=7.5)
    ax2.set_ylabel("Asentamiento S (mm)", fontsize=7.5)
    ax2.set_title("Asentamientos y Pronostico Asaoka", fontsize=8.1, fontweight="bold")
    ax2.grid(True, linestyle=":", alpha=0.45)
    ax2.legend(fontsize=6.5, loc="lower left")
    ax2.tick_params(labelsize=6.8)

    fig.tight_layout(pad=0.85)
    buf = io.BytesIO()
    fig.savefig(buf, format="png", dpi=220)
    plt.close(fig)
    return buf.getvalue()


def _draw_header(pdf: FPDF, title: str, site: dict[str, Any], cfg: dict[str, Any], accent: tuple[int, int, int]) -> None:
    y0 = 10.0
    w = pdf.w - 24.0
    pdf.set_draw_color(30, 41, 59)
    pdf.set_line_width(0.35)
    pdf.rect(12.0, y0, w, 20.0)
    pdf.line(44.0, y0, 44.0, y0 + 20.0)
    pdf.line(12.0 + w - 34.0, y0, 12.0 + w - 34.0, y0 + 20.0)

    logo_c = _b64_to_bytes(cfg.get("logo_company_b64"))
    if logo_c:
        pdf.image(io.BytesIO(logo_c), x=14.0, y=y0 + 2.0, w=28.0, h=16.0)
    else:
        pdf.set_xy(13.0, y0 + 5.5)
        pdf.set_font("Helvetica", "B", 6.8)
        pdf.set_text_color(*accent)
        pdf.multi_cell(30.0, 3.4, _s(cfg.get("company_name", "BENCHLINE AUSCULTACION")[:36]), align="C")

    pdf.set_fill_color(*accent)
    pdf.rect(44.0, y0, w - 66.0, 6.2, "F")
    pdf.set_xy(45.0, y0 + 1.1)
    pdf.set_font("Helvetica", "B", 8.2)
    pdf.set_text_color(255, 255, 255)
    pdf.cell(w - 68.0, 4.2, _s(title), align="C")

    pdf.set_text_color(15, 23, 42)
    pdf.set_xy(45.5, y0 + 7.2)
    pdf.set_font("Helvetica", "B", 7.4)
    pdf.cell(w - 69.0, 4.0, _s(f"Proyecto: {site.get('name', '')}"[:74]), new_x=XPos.LEFT, new_y=YPos.NEXT)
    pdf.set_font("Helvetica", "", 7.0)
    pdf.cell(w - 69.0, 3.8, _s(f"Cliente: {cfg.get('client_name') or site.get('client','')} | Ubicacion: {cfg.get('location') or site.get('location','')}"[:86]), new_x=XPos.LEFT, new_y=YPos.NEXT)
    pdf.cell(w - 69.0, 3.8, _s(f"Codigo: {cfg.get('project_code','')} | Norma: ASTM D6230 / KLION TARP | Fecha: {datetime.now().strftime('%Y-%m-%d')}"[:92]))

    logo_cl = _b64_to_bytes(cfg.get("logo_client_b64"))
    if logo_cl:
        pdf.image(io.BytesIO(logo_cl), x=12.0 + w - 32.0, y=y0 + 2.0, w=30.0, h=16.0)
    else:
        pdf.set_xy(12.0 + w - 33.0, y0 + 4.8)
        pdf.set_font("Helvetica", "B", 7.8)
        pdf.set_text_color(*accent)
        pdf.cell(32.0, 4.2, _s(cfg.get("revision", "Rev. 0")), align="C", new_x=XPos.LEFT, new_y=YPos.NEXT)
        pdf.set_font("Helvetica", "", 6.7)
        pdf.set_text_color(71, 85, 105)
        pdf.cell(32.0, 3.7, _s(f"Monitor v{__version__}"), align="C", new_x=XPos.LEFT, new_y=YPos.NEXT)
        pdf.cell(32.0, 3.7, f"Pag. {pdf.page_no()}", align="C")

    pdf.set_text_color(15, 23, 42)
    pdf.set_y(y0 + 22.8)


def _draw_signatures(pdf: FPDF, cfg: dict[str, Any], y_pos: float | None = None) -> None:
    y = y_pos if y_pos is not None else pdf.h - 25.5
    w = pdf.w - 24.0
    col_w = w / 3.0
    roles = [
        ("ELABORO / INSTRUMENTACION", cfg.get("engineer_name") or "-", cfg.get("sig_operator_b64")),
        ("REVISO", cfg.get("reviewer_name") or "-", cfg.get("sig_reviewer_b64")),
        ("APROBO", cfg.get("approver_name") or "-", cfg.get("sig_approver_b64")),
    ]
    pdf.set_draw_color(148, 163, 184)
    pdf.set_line_width(0.25)
    for i, (role, name, sig_b64) in enumerate(roles):
        x = 12.0 + i * col_w
        pdf.rect(x, y, col_w, 17.5)
        sig_bytes = _b64_to_bytes(sig_b64)
        if sig_bytes:
            pdf.image(io.BytesIO(sig_bytes), x=x + 8.0, y=y + 1.5, w=col_w - 16.0, h=8.5)
        pdf.set_xy(x + 1.5, y + 10.4)
        pdf.set_font("Helvetica", "B", 6.4)
        pdf.set_text_color(71, 85, 105)
        pdf.cell(col_w - 3.0, 3.1, _s(role), align="C", new_x=XPos.LEFT, new_y=YPos.NEXT)
        pdf.set_font("Helvetica", "", 7.0)
        pdf.set_text_color(15, 23, 42)
        pdf.cell(col_w - 3.0, 3.3, _s(name[:36]), align="C")


def _table(pdf: FPDF, headers: list[str], rows: list[list[str]], widths: list[float], accent: tuple[int, int, int]) -> None:
    pdf.set_fill_color(*accent)
    pdf.set_text_color(255, 255, 255)
    pdf.set_font("Helvetica", "B", 6.8)
    for h, w in zip(headers, widths):
        pdf.cell(w, 5.0, _s(h), border=1, fill=True, align="C")
    pdf.ln()
    pdf.set_text_color(15, 23, 42)
    pdf.set_font("Helvetica", "", 6.7)
    for idx, row in enumerate(rows):
        pdf.set_fill_color(248, 250, 252) if idx % 2 == 1 else pdf.set_fill_color(255, 255, 255)
        for val, w in zip(row, widths):
            pdf.cell(w, 4.6, _s(val), border=1, fill=True, align="C")
        pdf.ln()


def build_monitor_pdf(site: dict[str, Any], analysis: dict[str, Any], template: str | None = None) -> bytes:
    cfg = site.get("report_config") or {}
    tpl = (template or cfg.get("template_style") or "boletin_auscultacion_klion").strip().lower()
    accent = (15, 118, 110) if tpl == "boletin_auscultacion_klion" else ((2, 132, 199) if tpl == "informe_inclinometro_astm" else (180, 83, 9))

    pdf = FPDF(orientation="P", unit="mm", format="Letter")
    pdf.set_auto_page_break(auto=False)
    pdf.set_margins(12.0, 10.0, 12.0)

    incs = analysis.get("inclinometers") or []
    inc0 = incs[0] if incs else {}
    pzr = analysis.get("piezometers") or {}
    setr = analysis.get("settlements") or {}
    tarp = analysis.get("tarp") or {}

    if tpl == "resumen_tarp":
        pdf.add_page()
        _draw_header(pdf, "RESUMEN EJECUTIVO DE ALERTAS TARP — AUSCULTACION GEOTECNICA", site, cfg, accent)
        pdf.set_font("Helvetica", "B", 9.0)
        pdf.set_text_color(*accent)
        pdf.cell(0, 6.0, _s(f"NIVEL GLOBAL TARP: {tarp.get('overall_level', 'VERDE')} — {tarp.get('overall_action', '')[:95]}"), new_x=XPos.LMARGIN, new_y=YPos.NEXT)
        pdf.ln(2.0)
        rows = [
            [it["instrument_id"], it["category"], it["metric"], it["qc"], it["level"], it["action"][:52]]
            for it in (tarp.get("items") or [])
        ]
        _table(pdf, ["Sensor", "Tipo", "Lectura Actual", "QC", "TARP", "Accion Recomendada"],
               rows, [20, 30, 38, 18, 18, 67.6], accent)
        pdf.ln(3.5)
        pdf.image(io.BytesIO(_fig_pz_and_settle(pzr, setr)), x=12.0, y=pdf.get_y(), w=pdf.w - 24.0)
        _draw_signatures(pdf, cfg, y_pos=pdf.h - 25.0)
        return bytes(pdf.output())

    # Página 1: Estado TARP + Inclinómetro 4 paneles (IncliNalysis) + Tabla Checksum/Campañas
    pdf.add_page()
    head1 = "BOLETIN INTEGRAL DE AUSCULTACION GEOTECNICA (KLION / INCLINALYSIS)" if tpl == "boletin_auscultacion_klion" else "INFORME TECNICO INCLINOMETRICO — ASTM D6230 & CHECKSUM QC"
    _draw_header(pdf, head1, site, cfg, accent)

    kpis = [
        ("NIVEL TARP GLOBAL", str(tarp.get("overall_level", "VERDE"))),
        ("INCLINOMETRO MAX.", f"{inc0.get('latest_max_mm', 0):.1f} mm ({inc0.get('latest_velocity_mm_day', 0):.2f} mm/d)"),
        ("ZONA DE CIZALLA", f"Z = {inc0.get('shear_zone_depth_m', 0):.1f} m | Az {inc0.get('latest_vector_az_deg', 0):.0f} deg"),
        ("QC CHECKSUM / BIAS", f"{inc0.get('latest_checksum_status', 'OK')} | {'Auto' if inc0.get('auto_bias_correction') else 'Raw'}"),
    ]
    kw = (pdf.w - 24.0) / 4.0
    yk = pdf.get_y()
    for i, (lbl, val) in enumerate(kpis):
        xk = 12.0 + i * kw
        pdf.set_fill_color(244, 249, 248)
        pdf.set_draw_color(*accent)
        pdf.rect(xk, yk, kw - 1.4, 12.5, "DF")
        pdf.set_xy(xk + 1.8, yk + 1.5)
        pdf.set_font("Helvetica", "B", 6.2)
        pdf.set_text_color(71, 85, 105)
        pdf.cell(kw - 5.0, 3.2, _s(lbl), new_x=XPos.LEFT, new_y=YPos.NEXT)
        pdf.set_font("Helvetica", "B", 8.6)
        pdf.set_text_color(*accent)
        pdf.cell(kw - 5.0, 5.8, _s(val))
    pdf.set_text_color(15, 23, 42)
    pdf.set_y(yk + 15.0)

    if inc0 and not inc0.get("error"):
        pdf.set_font("Helvetica", "B", 8.1)
        pdf.set_text_color(*accent)
        fuk = inc0.get("fukuzono") or {}
        pdf.cell(0, 4.8, _s(f"1. ANALISIS INCLINOMETRICO {inc0.get('id','')} — {inc0.get('name','')} | Fukuzono (1/v): {fuk.get('status','')}"), new_x=XPos.LMARGIN, new_y=YPos.NEXT)
        pdf.image(io.BytesIO(_fig_inclinometer_4panel(inc0)), x=12.0, y=pdf.get_y(), w=pdf.w - 24.0)
        pdf.set_y(pdf.get_y() + 75.5)

        pdf.set_font("Helvetica", "B", 8.0)
        pdf.set_text_color(*accent)
        pdf.cell(0, 4.8, "2. CONTROL DE CALIDAD ASTM D6230 (CHECKSUMS A0+A180 / B0+B180 Y CORRECCION BIAS-SHIFT)", new_x=XPos.LMARGIN, new_y=YPos.NEXT)
        ep_rows = [
            [
                ep["date"],
                f"{ep['top_cum_a_mm']:.2f}",
                f"{ep['top_cum_b_mm']:.2f}",
                f"{ep['max_resultant_mm']:.2f}",
                f"{ep['checksum_qc']['mean_a']:.1f} (+/-{ep['checksum_qc']['max_dev_a']:.1f})",
                f"{ep['checksum_qc']['mean_b']:.1f} (+/-{ep['checksum_qc']['max_dev_b']:.1f})",
                ep["bias_note"][:28],
                ep["checksum_qc"]["status"],
            ]
            for ep in (inc0.get("epochs") or [])
        ]
        _table(
            pdf,
            ["Fecha", "Acum. A", "Acum. B", "Res. (mm)", "Chk A (dev)", "Chk B (dev)", "Bias-Shift", "QC"],
            ep_rows, [21, 18, 18, 19, 27, 27, 43, 18.6], accent,
        )

    if tpl == "informe_inclinometro_astm":
        pdf.ln(3.0)
        pdf.set_font("Helvetica", "", 7.2)
        pdf.multi_cell(pdf.w - 24.0, 3.8, _s(cfg.get("notes", "")))
        _draw_signatures(pdf, cfg, y_pos=pdf.h - 25.0)
        return bytes(pdf.output())

    # Página 2 (Boletín Integral KLION): Piezómetros VW + Asentamientos Asaoka + Matriz TARP
    pdf.add_page()
    _draw_header(pdf, "BOLETIN INTEGRAL — PIEZOMETRIA VW, ASENTAMIENTOS ASAOKA Y MATRIZ TARP", site, cfg, accent)

    pdf.set_font("Helvetica", "B", 8.1)
    pdf.set_text_color(*accent)
    pdf.cell(0, 4.8, "3. PIEZOMETROS DE CUERDA VIBRANTE (CORRELACION LLUVIA) Y CONSOLIDACION ASAOKA", new_x=XPos.LMARGIN, new_y=YPos.NEXT)
    pdf.image(io.BytesIO(_fig_pz_and_settle(pzr, setr)), x=12.0, y=pdf.get_y(), w=pdf.w - 24.0)
    pdf.set_y(pdf.get_y() + 73.0)

    pdf.set_font("Helvetica", "B", 8.0)
    pdf.set_text_color(*accent)
    pdf.cell(0, 4.8, "4. RESUMEN DE PIEZOMETROS VW Y CELDAS DE ASENTAMIENTO (ASAOKA & DISTORSION ANGULAR)", new_x=XPos.LMARGIN, new_y=YPos.NEXT)
    inst_rows = []
    for pz in (pzr.get("piezometers") or []):
        inst_rows.append([
            pz["id"], "Piezometro VW", f"Prof. {pz['tip_depth_m']:.1f} m",
            f"u={pz['latest_u_kpa']:.1f} kPa (du={pz['latest_delta_u_kpa']:+.1f})",
            f"ru={pz['latest_ru']:.3f} | NF -{pz['latest_water_depth_m']:.2f} m",
            f"r(lluvia 7d)={pz['corr_rain_7d']:.2f}",
        ])
    for sn in (setr.get("sensors") or []):
        asa = sn.get("asaoka") or {}
        asa_txt = f"Sinf={asa['s_inf_mm']:.1f} mm (U={asa['u_pct']:.0f}%)" if asa.get("valid") else "Serie en desarrollo"
        inst_rows.append([
            sn["id"], "Celda Asent.", f"Vano {setr.get('span_l_m',12):.0f} m",
            f"S={sn['latest_mm']:.1f} mm ({sn['latest_rate_mm_week']:.2f} mm/sem)",
            asa_txt,
            f"Dist. {setr.get('angular_ratio_str','-')}",
        ])
    _table(pdf, ["ID", "Instrumento", "Referencia", "Lectura Reciente", "Interpretacion", "Indice / Correl."],
           inst_rows, [20, 25, 24, 46, 44, 32.6], accent)

    pdf.ln(3.0)
    pdf.set_font("Helvetica", "B", 8.0)
    pdf.set_text_color(*accent)
    pdf.cell(0, 4.8, _s(f"5. MATRIZ DE UMBRALES DE ALERTA TARP (KLION) — ESTADO GLOBAL: {tarp.get('overall_level','VERDE')}"), new_x=XPos.LMARGIN, new_y=YPos.NEXT)
    tarp_rows = [
        [it["instrument_id"], it["category"], it["metric"], it["qc"], it["level"], it["action"][:50]]
        for it in (tarp.get("items") or [])
    ]
    _table(pdf, ["Sensor", "Categoria", "Metrica Actual", "QC", "Nivel TARP", "Protocolo de Accion"],
           tarp_rows, [20, 28, 38, 17, 19, 69.6], accent)

    pdf.ln(2.5)
    pdf.set_font("Helvetica", "", 7.1)
    pdf.set_text_color(15, 23, 42)
    pdf.multi_cell(pdf.w - 24.0, 3.7, _s(cfg.get("notes", "")))
    _draw_signatures(pdf, cfg, y_pos=pdf.h - 25.0)
    return bytes(pdf.output())


def build_monitor_xlsx(site: dict[str, Any], analysis: dict[str, Any]) -> bytes:
    """Libro Excel formulado de 5 hojas para Benchline Monitor (TARP, Inclinómetros ASTM D6230 con fórmulas A0/A180, Piezómetros, Asentamientos, Lluvia)."""
    wb = Workbook()
    teal = PatternFill("solid", fgColor="0F766E")
    navy = PatternFill("solid", fgColor="1E3A5F")
    zebra = PatternFill("solid", fgColor="F8FAFC")
    f_title = Font(name="Calibri", size=12, bold=True, color="FFFFFF")
    f_hdr = Font(name="Calibri", size=10, bold=True, color="FFFFFF")
    f_body = Font(name="Calibri", size=10, color="0F172A")
    f_bold = Font(name="Calibri", size=10, bold=True, color="0F172A")
    thin = Side(style="thin", color="CBD5E1")
    border = Border(left=thin, right=thin, top=thin, bottom=thin)
    c_al = Alignment(horizontal="center", vertical="center", wrap_text=True)

    def banner(ws, mc: int, title: str, fill) -> None:
        ws.merge_cells(start_row=1, start_column=1, end_row=1, end_column=mc)
        c = ws.cell(1, 1, title)
        c.font = f_title
        c.fill = fill
        ws.row_dimensions[1].height = 24

    # Hoja 1: Resumen TARP
    ws1 = wb.active
    ws1.title = "Resumen_TARP"
    banner(ws1, 6, f"MATRIZ TARP KLION — {site.get('name', '')} (Benchline Monitor v{__version__})", teal)
    h1 = ["ID Sensor", "Categoria", "Metrica Actual", "QC", "Nivel TARP", "Protocolo de Accion"]
    for j, h in enumerate(h1, 1):
        c = ws1.cell(3, j, h); c.font = f_hdr; c.fill = navy; c.alignment = c_al; c.border = border
    for idx, it in enumerate((analysis.get("tarp") or {}).get("items") or [], start=4):
        for j, v in enumerate([it["instrument_id"], it["category"], it["metric"], it["qc"], it["level"], it["action"]], 1):
            c = ws1.cell(idx, j, v); c.font = f_bold if j in (1, 5) else f_body; c.border = border
            if idx % 2 == 0: c.fill = zebra
    for j, w in enumerate([14, 22, 28, 14, 14, 58], 1):
        ws1.column_dimensions[get_column_letter(j)].width = w

    # Hoja 2: Inclinometro_ASTM_D6230 (con fórmulas vivas de A0-A180 y Checksum A0+A180!)
    ws2 = wb.create_sheet("Inclinometro_ASTM_D6230")
    incs_raw = site.get("inclinometers") or []
    inc0_raw = incs_raw[0] if incs_raw else {}
    ep_last_raw = (inc0_raw.get("epochs") or [{}])[-1]
    inc0_res = (analysis.get("inclinometers") or [{}])[0]
    ep_last_res = (inc0_res.get("epochs") or [{}])[-1]
    banner(ws2, 11, f"REDUCCION INCLINOMETRICA ASTM D6230 — {inc0_raw.get('id','INC-01')} ({ep_last_raw.get('date','')}) — FORMULAS VIVAS", navy)
    ws2["A3"], ws2["B3"] = "Constante Sonda K", float(inc0_raw.get("probe_constant", 25000.0))
    ws2["C3"], ws2["D3"] = "Paso L (mm)", float(inc0_raw.get("gauge_length_mm", 500.0))
    ws2["E3"], ws2["F3"] = "Factor (mm/u)", "=D3/B3"
    h2 = ["Prof. Z (m)", "A0", "A180", "B0", "B180", "dA raw (mm)", "dB raw (mm)", "Checksum A", "Checksum B", "Acum. A (mm)", "Acum. B (mm)"]
    for j, h in enumerate(h2, 1):
        c = ws2.cell(5, j, h); c.font = f_hdr; c.fill = teal; c.alignment = c_al; c.border = border
    raw_by_z = {round(float(r["depth_m"]), 3): r for r in (ep_last_raw.get("readings") or [])}
    for idx, pr in enumerate(ep_last_res.get("profile") or [], start=6):
        rr = raw_by_z.get(round(pr["depth_m"], 3), {})
        vals = [
            pr["depth_m"], rr.get("a0", 0), rr.get("a180", 0), rr.get("b0", 0), rr.get("b180", 0),
            f"=0.5*(B{idx}-C{idx})*$F$3", f"=0.5*(D{idx}-E{idx})*$F$3",
            f"=B{idx}+C{idx}", f"=D{idx}+E{idx}", pr["cum_a_mm"], pr["cum_b_mm"],
        ]
        for j, v in enumerate(vals, 1):
            c = ws2.cell(idx, j, v); c.font = f_body; c.alignment = c_al; c.border = border
            if idx % 2 == 0: c.fill = zebra
    for j, w in enumerate([12, 10, 10, 10, 10, 13, 13, 13, 13, 14, 14], 1):
        ws2.column_dimensions[get_column_letter(j)].width = w

    # Hoja 3: Piezometros_VW
    ws3 = wb.create_sheet("Piezometros_VW")
    banner(ws3, 8, "PIEZOMETROS DE CUERDA VIBRANTE — PRESION DE POROS Y NIVEL FREATICO", teal)
    h3 = ["Piezometro", "Fecha", "u (kPa)", "du (kPa)", "Columna hw (m)", "Prof. NF (m)", "Cota NF (m)", "ru"]
    for j, h in enumerate(h3, 1):
        c = ws3.cell(3, j, h); c.font = f_hdr; c.fill = navy; c.alignment = c_al; c.border = border
    r_i = 4
    for pz in (analysis.get("piezometers") or {}).get("piezometers") or []:
        for s in pz.get("series") or []:
            vals = [pz["id"], s["date"], s["u_kpa"], s["delta_u_kpa"], f"=C{r_i}/9.81", s["water_depth_m"], s["water_elev_m"], s["ru"]]
            for j, v in enumerate(vals, 1):
                c = ws3.cell(r_i, j, v); c.font = f_body; c.alignment = c_al; c.border = border
            r_i += 1
    for j, w in enumerate([14, 13, 12, 12, 15, 13, 13, 10], 1):
        ws3.column_dimensions[get_column_letter(j)].width = w

    # Hoja 4: Asentamientos_Asaoka
    ws4 = wb.create_sheet("Asentamientos_Asaoka")
    banner(ws4, 5, "CELDAS DE ASENTAMIENTO Y CONSOLIDACION ASAOKA", navy)
    h4 = ["Sensor", "Fecha", "Dias", "Asentamiento S (mm)", "Tasa (mm/sem)"]
    for j, h in enumerate(h4, 1):
        c = ws4.cell(3, j, h); c.font = f_hdr; c.fill = teal; c.alignment = c_al; c.border = border
    r_i = 4
    for sn in (analysis.get("settlements") or {}).get("sensors") or []:
        for s in sn.get("series") or []:
            for j, v in enumerate([sn["id"], s["date"], s["days"], s["settlement_mm"], s["rate_mm_week"]], 1):
                c = ws4.cell(r_i, j, v); c.font = f_body; c.alignment = c_al; c.border = border
            r_i += 1
    for j, w in enumerate([14, 13, 10, 20, 16], 1):
        ws4.column_dimensions[get_column_letter(j)].width = w

    # Hoja 5: Lluvia_Antecedente
    ws5 = wb.create_sheet("Lluvia_Antecedente")
    banner(ws5, 3, "PRECIPITACION DIARIA Y ACUMULADA", teal)
    for j, h in enumerate(["Fecha", "Lluvia diaria (mm)", "Acumulada (mm)"], 1):
        c = ws5.cell(3, j, h); c.font = f_hdr; c.fill = navy; c.alignment = c_al; c.border = border
    for idx, rf in enumerate((analysis.get("piezometers") or {}).get("rainfall") or [], start=4):
        ws5.cell(idx, 1, rf["date"]).border = border
        ws5.cell(idx, 2, rf["rain_mm"]).border = border
        ws5.cell(idx, 3, f"=SUM($B$4:B{idx})").border = border
    for j, w in enumerate([14, 18, 18], 1):
        ws5.column_dimensions[get_column_letter(j)].width = w

    out = io.BytesIO()
    wb.save(out)
    return out.getvalue()
