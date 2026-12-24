"""Motor de Celdas de Asentamiento, Prismas Topográficos y Consolidación Asaoka (1978):
- Series temporales S(t) en mm y velocidad semanal (mm/sem)
- Método gráfico de Asaoka (S_i = beta_0 + beta_1 * S_{i-1} -> S_inf = beta_0 / (1 - beta_1) y grado U%)
- Asentamiento diferencial ΔS y distorsión angular β = ΔS / L vs. límites Bjerrum / NSR-10."""

from __future__ import annotations

from datetime import datetime
from typing import Any

import numpy as np


def _parse_date(s: str) -> datetime:
    try:
        return datetime.strptime(s[:10], "%Y-%m-%d")
    except ValueError:
        return datetime(2026, 1, 1)


def solve_settlements(sensors: list[dict[str, Any]], span_l_m: float = 12.0) -> dict[str, Any]:
    """Procesa celdas de asentamiento y prismas, incluyendo regresión Asaoka y distorsión angular."""
    out: list[dict[str, Any]] = []
    for sn in sensors:
        recs = sorted(sn.get("readings") or [], key=lambda r: str(r.get("date", "")))
        if not recs:
            continue
        t0 = _parse_date(str(recs[0]["date"]))
        series = []
        for i, r in enumerate(recs):
            dt = _parse_date(str(r["date"]))
            days = (dt - t0).days
            s_mm = float(r.get("settlement_mm", 0.0))
            if i == 0:
                rate_wk = 0.0
            else:
                dd = max(1, days - series[-1]["days"])
                rate_wk = ((s_mm - series[-1]["settlement_mm"]) / dd) * 7.0
            series.append({
                "date": str(r["date"])[:10],
                "days": days,
                "settlement_mm": round(s_mm, 2),
                "rate_mm_week": round(rate_wk, 2),
            })

        # Método de Asaoka sobre pasos equidistantes interpolados (si la serie tiene >= 4 puntos y crece)
        asaoka = {"valid": False, "beta0": 0.0, "beta1": 0.0, "s_inf_mm": None, "u_pct": None, "points": []}
        s_vals = np.array([x["settlement_mm"] for x in series], dtype=float)
        d_vals = np.array([x["days"] for x in series], dtype=float)
        if len(series) >= 5 and np.ptp(d_vals) >= 14 and float(np.max(np.abs(s_vals))) > 2.0:
            # Interpolar en 6 intervalos iguales Δt para cumplir rigurosamente Asaoka (1978)
            t_grid = np.linspace(d_vals[0], d_vals[-1], 7)
            s_grid = np.interp(t_grid, d_vals, np.abs(s_vals))
            x_prev = s_grid[:-1]
            y_curr = s_grid[1:]
            if np.std(x_prev) > 0.2:
                b1, b0 = np.polyfit(x_prev, y_curr, 1)
                if 0.15 < b1 < 0.985 and b0 > 0:
                    s_inf = float(b0 / (1.0 - b1))
                    s_last = float(abs(s_vals[-1]))
                    u_pct = min(100.0, (s_last / max(s_inf, 1e-3)) * 100.0)
                    asaoka = {
                        "valid": True,
                        "beta0": round(float(b0), 3),
                        "beta1": round(float(b1), 4),
                        "s_inf_mm": round(s_inf, 1),
                        "u_pct": round(u_pct, 1),
                        "points": [{"s_prev": round(float(a), 2), "s_curr": round(float(b), 2)} for a, b in zip(x_prev, y_curr)],
                    }

        latest = series[-1]
        out.append({
            "id": sn.get("id", "CA-01"),
            "name": sn.get("name", "Celda Asentamiento"),
            "lat": sn.get("lat"),
            "lon": sn.get("lon"),
            "latest_mm": latest["settlement_mm"],
            "latest_rate_mm_week": latest["rate_mm_week"],
            "max_mm": round(float(max(abs(x["settlement_mm"]) for x in series)), 2),
            "asaoka": asaoka,
            "series": series,
        })

    # Asentamiento diferencial y distorsión angular entre sensores
    diff_mm = 0.0
    ang_dist = 0.0
    if len(out) >= 2:
        vals = [abs(x["latest_mm"]) for x in out]
        diff_mm = round(max(vals) - min(vals), 2)
        ang_dist = (diff_mm / 1000.0) / max(1.0, float(span_l_m))

    return {
        "sensors": out,
        "differential_mm": diff_mm,
        "span_l_m": round(float(span_l_m), 2),
        "angular_distortion": round(ang_dist, 6),
        "angular_ratio_str": f"1 / {int(round(1.0 / ang_dist))}" if ang_dist > 1e-6 else "1 / ∞",
        "bjerrum_ok": bool(ang_dist <= (1.0 / 300.0)),
    }
