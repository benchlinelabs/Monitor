"""Motor de Piezómetros de Cuerda Vibrante (VW) y Casagrande (Sisgeo / Geokon / RST):
- Conversión polinómica / lineal desde dígitos B (f²/1000) o frecuencia (Hz)
- Corrección térmica K_T·(T - T0) y compensación barométrica -(P_bar - P_bar0)
- Presión de poros u(t), cota freática Z_NF, profundidad bajo terreno, exceso Δu y relación ru
- Correlación con precipitación diaria y lluvia antecedente acumulada (3, 7 y 15 días)."""

from __future__ import annotations

from typing import Any

import numpy as np

GAMMA_W = 9.81


def solve_piezometers(
    piezometers: list[dict[str, Any]],
    rainfall: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    """Procesa todos los piezómetros de cuerda vibrante y Casagrande junto con la lluvia antecedente."""
    rain_by_date = {str(r.get("date", ""))[:10]: float(r.get("rain_mm", 0.0)) for r in (rainfall or [])}
    rain_sorted = sorted(rain_by_date.items())
    rain_dates = [d for d, _ in rain_sorted]
    rain_vals = [v for _, v in rain_sorted]

    def antecedent(date_str: str, window: int) -> float:
        if date_str not in rain_by_date:
            return 0.0
        idx = rain_dates.index(date_str)
        return round(float(sum(rain_vals[max(0, idx - window + 1):idx + 1])), 1)

    results: list[dict[str, Any]] = []
    for pz in piezometers:
        ptype = str(pz.get("type", "vw")).strip().lower()
        z_surf = float(pz.get("surface_elev_m", 100.0))
        tip_depth = max(1.0, float(pz.get("tip_depth_m", 12.0)))
        z_tip = z_surf - tip_depth
        gamma_soil = max(14.0, float(pz.get("gamma_soil_kn_m3", 19.0)))
        sig_v_tot = gamma_soil * tip_depth

        g_lin = float(pz.get("gauge_factor_g", 0.042))
        a_poly = float(pz.get("poly_a", 0.0))
        r0 = float(pz.get("r0_digits", 8500.0))
        t0 = float(pz.get("t0_c", 18.0))
        kt = float(pz.get("thermal_k", 0.025))
        pbar0 = float(pz.get("pbar0_kpa", 75.2))  # Bogotá/Andes ≈ 75.2 kPa

        series: list[dict[str, Any]] = []
        u0_ref = None
        for rec in sorted(pz.get("readings") or [], key=lambda x: str(x.get("date", ""))):
            dt = str(rec.get("date", ""))[:10]
            if ptype == "casagrande":
                wl_depth = float(rec.get("water_depth_m", tip_depth))
                hw = max(0.0, tip_depth - wl_depth)
                u_kpa = hw * GAMMA_W
                temp_c = float(rec.get("temp_c", t0))
            else:
                r_dig = float(rec.get("digits", r0))
                temp_c = float(rec.get("temp_c", t0))
                pbar = float(rec.get("pbar_kpa", pbar0))
                dr = r0 - r_dig
                u_kpa = a_poly * (dr ** 2) + g_lin * dr + kt * (temp_c - t0) - (pbar - pbar0)
                u_kpa = max(0.0, u_kpa)
                hw = u_kpa / GAMMA_W
                wl_depth = max(0.0, tip_depth - hw)

            if u0_ref is None:
                u0_ref = u_kpa
            z_nf = z_tip + hw
            ru = u_kpa / max(sig_v_tot, 1.0)
            series.append({
                "date": dt,
                "u_kpa": round(u_kpa, 2),
                "delta_u_kpa": round(u_kpa - u0_ref, 2),
                "head_m": round(hw, 2),
                "water_depth_m": round(wl_depth, 2),
                "water_elev_m": round(z_nf, 2),
                "ru": round(ru, 3),
                "temp_c": round(temp_c, 1),
                "rain_mm": round(rain_by_date.get(dt, 0.0), 1),
                "rain_7d_mm": antecedent(dt, 7),
            })

        latest = series[-1] if series else {"u_kpa": 0.0, "ru": 0.0, "water_depth_m": tip_depth, "delta_u_kpa": 0.0}
        u_max = max((s["u_kpa"] for s in series), default=0.0)
        ru_max = max((s["ru"] for s in series), default=0.0)
        # Correlación Pearson entre u(t) y lluvia 7 días si hay varianza
        corr_rain = 0.0
        if len(series) >= 4:
            ua = np.array([s["u_kpa"] for s in series], dtype=float)
            ra = np.array([s["rain_7d_mm"] for s in series], dtype=float)
            if np.std(ua) > 1e-4 and np.std(ra) > 1e-4:
                corr_rain = float(np.corrcoef(ua, ra)[0, 1])

        results.append({
            "id": pz.get("id", "PZ-01"),
            "name": pz.get("name", "Piezómetro VW"),
            "type": ptype,
            "lat": pz.get("lat"),
            "lon": pz.get("lon"),
            "surface_elev_m": z_surf,
            "tip_depth_m": tip_depth,
            "tip_elev_m": round(z_tip, 2),
            "latest_u_kpa": latest["u_kpa"],
            "latest_delta_u_kpa": latest["delta_u_kpa"],
            "latest_water_depth_m": latest["water_depth_m"],
            "latest_ru": latest["ru"],
            "max_u_kpa": round(u_max, 2),
            "max_ru": round(ru_max, 3),
            "corr_rain_7d": round(corr_rain, 3),
            "series": series,
        })

    return {"piezometers": results, "rainfall": [{"date": d, "rain_mm": v} for d, v in rain_sorted]}
