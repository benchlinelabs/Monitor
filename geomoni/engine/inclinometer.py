"""Motor de Inclinómetros — ASTM D6230 / IncliNalysis (RST) / KLION (Sisgeo):
- Reducción exacta de lecturas bidireccionales A0, A180, B0, B180 cada 0.5 m
- Checksums de control de calidad (A0 + A180, B0 + B180) con media, desviación estándar y bandera KLION (±50 u.)
- Corrección de Bias-Shift (Mikkelsen / IncliNalysis): manual o detección automática sobre zona de cizalla
- Rotación azimutal (θ°), integración Acumulada (base fija o cabeza fija), Incremental y Vector Polar Resultante
- Detección automática de profundidad de superficie de falla y pronóstico de velocidad inversa Fukuzono (1/v)."""

from __future__ import annotations

import math
from datetime import datetime
from typing import Any

import numpy as np


def _parse_date(date_str: str) -> datetime:
    for fmt in ("%Y-%m-%d", "%Y/%m/%d", "%d/%m/%Y"):
        try:
            return datetime.strptime(date_str[:10], fmt)
        except ValueError:
            continue
    return datetime(2026, 1, 1)


def solve_inclinometer(inc: dict[str, Any]) -> dict[str, Any]:
    """Procesa todas las campañas de un inclinómetro conforme a ASTM D6230, IncliNalysis y KLION."""
    epochs_in = inc.get("epochs") or []
    if len(epochs_in) < 2:
        return {"error": "Se requieren al menos 2 campañas (lectura cero + lectura actual).", "epochs": []}

    k_probe = max(100.0, float(inc.get("probe_constant", 25000.0)))
    gauge_mm = max(100.0, float(inc.get("gauge_length_mm", 500.0)))
    scale_mm = gauge_mm / k_probe
    az_deg = float(inc.get("azimuth_a_deg", 0.0))
    az_rad = math.radians(az_deg)
    fix_mode = str(inc.get("fixity", "bottom")).strip().lower()
    chk_limit = float(inc.get("checksum_limit", 50.0))
    auto_bias = bool(inc.get("auto_bias_correction", False))

    # Ordenar épocas cronológicamente; la primera es la lectura base (cero)
    epochs_sorted = sorted(epochs_in, key=lambda e: _parse_date(str(e.get("date", "2026-01-01"))))
    base_ep = epochs_sorted[0]
    base_readings = sorted(base_ep.get("readings") or [], key=lambda r: float(r["depth_m"]))
    depths = np.array([float(r["depth_m"]) for r in base_readings], dtype=float)
    n_z = len(depths)
    if n_z < 3:
        return {"error": "Se requieren al menos 3 profundidades de lectura.", "epochs": []}

    def extract_arrays(ep: dict[str, Any]) -> tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray]:
        by_z = {round(float(r["depth_m"]), 3): r for r in (ep.get("readings") or [])}
        a0 = np.array([float((by_z.get(round(z, 3)) or {}).get("a0", 0.0)) for z in depths], dtype=float)
        a180 = np.array([float((by_z.get(round(z, 3)) or {}).get("a180", 0.0)) for z in depths], dtype=float)
        b0 = np.array([float((by_z.get(round(z, 3)) or {}).get("b0", 0.0)) for z in depths], dtype=float)
        b180 = np.array([float((by_z.get(round(z, 3)) or {}).get("b180", 0.0)) for z in depths], dtype=float)
        return a0, a180, b0, b180

    ba0, ba180, bb0, bb180 = extract_arrays(base_ep)
    base_da = 0.5 * (ba0 - ba180) * scale_mm
    base_db = 0.5 * (bb0 - bb180) * scale_mm
    base_chk_a = ba0 + ba180
    base_chk_b = bb0 + bb180
    base_dt = _parse_date(str(base_ep.get("date", "2026-01-01")))

    processed_epochs: list[dict[str, Any]] = []
    shear_series: list[dict[str, Any]] = []

    for idx_e, ep in enumerate(epochs_sorted):
        a0, a180, b0, b180 = extract_arrays(ep)
        chk_a = a0 + a180
        chk_b = b0 + b180
        # Desviación de checksum respecto a la media de campaña (criterio KLION/ASTM D6230)
        mean_ca = float(np.mean(chk_a))
        std_ca = float(np.std(chk_a))
        max_dev_a = float(np.max(np.abs(chk_a - mean_ca)))
        mean_cb = float(np.mean(chk_b))
        std_cb = float(np.std(chk_b))
        max_dev_b = float(np.max(np.abs(chk_b - mean_cb)))
        # Detección de sesgo (bias-shift) respecto a lectura base
        bias_diff_a = float(np.mean(chk_a - base_chk_a))
        bias_diff_b = float(np.mean(chk_b - base_chk_b))

        da_raw = 0.5 * (a0 - a180) * scale_mm
        db_raw = 0.5 * (b0 - b180) * scale_mm
        inc_a = da_raw - base_da
        inc_b = db_raw - base_db

        # Corrección IncliNalysis Bias-Shift (Mikkelsen): manual por época o automática por diferencia en zona estable profunda
        bc = ep.get("bias_correction") or {}
        bias_applied = False
        bias_note = "Sin corrección"
        if idx_e > 0:
            if bc.get("enabled"):
                z_shift = float(bc.get("shift_depth_m", depths[-1]))
                da_corr = float(bc.get("delta_a_units", 0.0)) * scale_mm
                db_corr = float(bc.get("delta_b_units", 0.0)) * scale_mm
                mask = depths <= z_shift
                inc_a = inc_a - np.where(mask, da_corr, 0.0)
                inc_b = inc_b - np.where(mask, db_corr, 0.0)
                bias_applied = True
                bias_note = f"Manual (z≤{z_shift:.1f}m: ΔA={bc.get('delta_a_units',0):+.1f}u, ΔB={bc.get('delta_b_units',0):+.1f}u)"
            elif auto_bias and len(depths) >= 6:
                # Estima bias sistemático usando el 25 % más profundo (zona fija empotrada en basamento)
                k_bot = max(3, int(len(depths) * 0.25))
                drift_a = float(np.median(inc_a[-k_bot:]))
                drift_b = float(np.median(inc_b[-k_bot:]))
                if abs(drift_a) > 0.08 or abs(drift_b) > 0.08:
                    inc_a = inc_a - drift_a
                    inc_b = inc_b - drift_b
                    bias_applied = True
                    bias_note = f"Auto ({drift_a/scale_mm:+.1f}u, {drift_b/scale_mm:+.1f}u)"

        # Rotación azimutal (A -> eje principal rotado, B -> perpendicular)
        if abs(az_deg) > 1e-4:
            inc_a_rot = inc_a * math.cos(az_rad) + inc_b * math.sin(az_rad)
            inc_b_rot = -inc_a * math.sin(az_rad) + inc_b * math.cos(az_rad)
        else:
            inc_a_rot, inc_b_rot = inc_a, inc_b

        # Integración acumulada (bottom-fixed estándar ASTM D6230 o top-fixed)
        if fix_mode == "top":
            cum_a = np.cumsum(inc_a_rot)
            cum_b = np.cumsum(inc_b_rot)
        else:
            cum_a = np.cumsum(inc_a_rot[::-1])[::-1]
            cum_b = np.cumsum(inc_b_rot[::-1])[::-1]

        res_mag = np.sqrt(cum_a ** 2 + cum_b ** 2)
        res_az = np.degrees(np.arctan2(cum_b, cum_a)) % 360.0
        inc_mag = np.sqrt(inc_a_rot ** 2 + inc_b_rot ** 2)

        peak_idx = int(np.argmax(res_mag))
        shear_idx = int(np.argmax(inc_mag))
        chk_ok = bool((max_dev_a <= chk_limit) and (max_dev_b <= chk_limit))
        ep_dt = _parse_date(str(ep.get("date", "2026-01-01")))
        days_el = max(0, (ep_dt - base_dt).days)

        profile = [
            {
                "depth_m": round(float(depths[i]), 2),
                "inc_a_mm": round(float(inc_a_rot[i]), 3),
                "inc_b_mm": round(float(inc_b_rot[i]), 3),
                "cum_a_mm": round(float(cum_a[i]), 2),
                "cum_b_mm": round(float(cum_b[i]), 2),
                "resultant_mm": round(float(res_mag[i]), 2),
                "vector_az_deg": round(float(res_az[i]), 1),
                "checksum_a": round(float(chk_a[i]), 1),
                "checksum_b": round(float(chk_b[i]), 1),
            }
            for i in range(n_z)
        ]

        processed_epochs.append({
            "date": str(ep.get("date", ""))[:10],
            "label": ep.get("label") or str(ep.get("date", ""))[:10],
            "days_from_base": days_el,
            "is_base": idx_e == 0,
            "max_resultant_mm": round(float(res_mag[peak_idx]), 2),
            "max_depth_m": round(float(depths[peak_idx]), 2),
            "top_cum_a_mm": round(float(cum_a[0]), 2),
            "top_cum_b_mm": round(float(cum_b[0]), 2),
            "top_resultant_mm": round(float(res_mag[0]), 2),
            "top_vector_az_deg": round(float(res_az[0]), 1),
            "shear_zone_depth_m": round(float(depths[shear_idx]), 2),
            "shear_peak_inc_mm": round(float(inc_mag[shear_idx]), 2),
            "checksum_qc": {
                "mean_a": round(mean_ca, 1),
                "std_a": round(std_ca, 1),
                "max_dev_a": round(max_dev_a, 1),
                "mean_b": round(mean_cb, 1),
                "std_b": round(std_cb, 1),
                "max_dev_b": round(max_dev_b, 1),
                "bias_shift_a": round(bias_diff_a, 1),
                "bias_shift_b": round(bias_diff_b, 1),
                "limit": chk_limit,
                "status": "OK" if chk_ok else "ALERTA CHECKSUM",
            },
            "bias_applied": bias_applied,
            "bias_note": bias_note,
            "profile": profile,
        })

    # Serie temporal en superficie / zona de cizalla y cálculo de velocidad + Fukuzono (1/v)
    latest = processed_epochs[-1]
    shear_z = latest["shear_zone_depth_m"]
    for i, pe in enumerate(processed_epochs):
        d_val = pe["top_resultant_mm"]
        if i == 0:
            vel = 0.0
        else:
            dt_d = max(1, pe["days_from_base"] - processed_epochs[i - 1]["days_from_base"])
            vel = (d_val - processed_epochs[i - 1]["top_resultant_mm"]) / dt_d
        inv_v = (1.0 / vel) if vel > 0.01 else None
        shear_series.append({
            "date": pe["date"],
            "days": pe["days_from_base"],
            "displacement_mm": round(d_val, 2),
            "velocity_mm_day": round(vel, 3),
            "inv_velocity_day_mm": round(inv_v, 3) if inv_v is not None else None,
        })

    # Regresión Fukuzono 1/v si los últimos 3 puntos muestran aceleración (pendiente negativa)
    fukuzono = {"accelerating": False, "predicted_failure_days": None, "slope": 0.0, "status": "Estable / Creep constante"}
    valid_iv = [s for s in shear_series[1:] if s["inv_velocity_day_mm"] is not None and s["velocity_mm_day"] > 0.05]
    if len(valid_iv) >= 3:
        tail = valid_iv[-min(4, len(valid_iv)):]
        ts = np.array([x["days"] for x in tail], dtype=float)
        ivs = np.array([x["inv_velocity_day_mm"] for x in tail], dtype=float)
        if np.ptp(ts) > 1.0:
            slope, intercept = np.polyfit(ts, ivs, 1)
            fukuzono["slope"] = round(float(slope), 5)
            if slope < -0.002 and ivs[-1] < ivs[0]:
                t_fail = -intercept / slope
                rem_days = t_fail - ts[-1]
                if 0 < rem_days < 365:
                    fukuzono["accelerating"] = True
                    fukuzono["predicted_failure_days"] = round(float(rem_days), 1)
                    fukuzono["status"] = f"Aceleración detectada (Fukuzono tf ≈ +{rem_days:.1f} días)"

    return {
        "id": inc.get("id", "INC-01"),
        "name": inc.get("name", "Inclinómetro INC-01"),
        "lat": inc.get("lat"),
        "lon": inc.get("lon"),
        "casing_depth_m": round(float(depths[-1]), 2),
        "azimuth_a_deg": az_deg,
        "fixity": fix_mode,
        "auto_bias_correction": auto_bias,
        "shear_zone_depth_m": shear_z,
        "latest_max_mm": latest["max_resultant_mm"],
        "latest_top_mm": latest["top_resultant_mm"],
        "latest_vector_az_deg": latest["top_vector_az_deg"],
        "latest_velocity_mm_day": shear_series[-1]["velocity_mm_day"],
        "latest_checksum_status": latest["checksum_qc"]["status"],
        "fukuzono": fukuzono,
        "time_series": shear_series,
        "epochs": processed_epochs,
    }
