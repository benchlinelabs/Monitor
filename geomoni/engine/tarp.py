"""Evaluador de Umbrales de Alerta TARP (Trigger Action Response Plan — estilo KLION Sisgeo):
Clasifica todos los instrumentos del proyecto en 4 niveles normativos (VERDE, AMARILLO, NARANJA, ROJO)
y emite acciones de ingeniería recomendadas."""

from __future__ import annotations

from typing import Any

LEVEL_ORDER = {"VERDE": 0, "AMARILLO": 1, "NARANJA": 2, "ROJO": 3}
LEVEL_ACTIONS = {
    "VERDE": "Operación normal. Mantener frecuencia programada.",
    "AMARILLO": "Pre-alerta. Aumentar frecuencia y revisar drenajes.",
    "NARANJA": "Alerta técnica. Revisión geotécnica inmediata.",
    "ROJO": "Alarma crítica. Activar protocolo de emergencia.",
}


def _classify(val: float, yellow: float, orange: float, red: float) -> str:
    v = abs(float(val))
    if v >= red:
        return "ROJO"
    if v >= orange:
        return "NARANJA"
    if v >= yellow:
        return "AMARILLO"
    return "VERDE"


def evaluate_tarp(
    inc_results: list[dict[str, Any]],
    pz_result: dict[str, Any],
    set_result: dict[str, Any],
    thresholds: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Evalúa matriz TARP integral a través de inclinómetros, piezómetros y celdas de asentamiento."""
    th = thresholds or {}
    inc_d = th.get("inc_disp_mm") or {"yellow": 15.0, "orange": 30.0, "red": 50.0}
    inc_v = th.get("inc_vel_mm_day") or {"yellow": 0.5, "orange": 1.5, "red": 3.0}
    pz_ru = th.get("pz_ru") or {"yellow": 0.30, "orange": 0.42, "red": 0.55}
    set_s = th.get("settle_mm") or {"yellow": 25.0, "orange": 50.0, "red": 80.0}

    items: list[dict[str, Any]] = []
    for inc in inc_results:
        if inc.get("error"):
            continue
        lvl_d = _classify(inc["latest_max_mm"], inc_d["yellow"], inc_d["orange"], inc_d["red"])
        lvl_v = _classify(inc["latest_velocity_mm_day"], inc_v["yellow"], inc_v["orange"], inc_v["red"])
        lvl = lvl_d if LEVEL_ORDER[lvl_d] >= LEVEL_ORDER[lvl_v] else lvl_v
        items.append({
            "instrument_id": inc["id"],
            "name": inc["name"],
            "category": "Inclinómetro",
            "lat": inc.get("lat"),
            "lon": inc.get("lon"),
            "metric": f"{inc['latest_max_mm']:.1f} mm | {inc['latest_velocity_mm_day']:.2f} mm/d",
            "qc": inc["latest_checksum_status"],
            "level": lvl,
            "action": LEVEL_ACTIONS[lvl],
        })

    for pz in (pz_result.get("piezometers") or []):
        lvl = _classify(pz["latest_ru"], pz_ru["yellow"], pz_ru["orange"], pz_ru["red"])
        items.append({
            "instrument_id": pz["id"],
            "name": pz["name"],
            "category": f"Piezómetro ({pz['type'].upper()})",
            "lat": pz.get("lat"),
            "lon": pz.get("lon"),
            "metric": f"u={pz['latest_u_kpa']:.1f} kPa | ru={pz['latest_ru']:.3f}",
            "qc": "OK",
            "level": lvl,
            "action": LEVEL_ACTIONS[lvl],
        })

    for sn in (set_result.get("sensors") or []):
        lvl = _classify(sn["latest_mm"], set_s["yellow"], set_s["orange"], set_s["red"])
        items.append({
            "instrument_id": sn["id"],
            "name": sn["name"],
            "category": "Celda Asentamiento",
            "lat": sn.get("lat"),
            "lon": sn.get("lon"),
            "metric": f"S={sn['latest_mm']:.1f} mm | {sn['latest_rate_mm_week']:.2f} mm/sem",
            "qc": "OK",
            "level": lvl,
            "action": LEVEL_ACTIONS[lvl],
        })

    overall = "VERDE"
    for it in items:
        if LEVEL_ORDER[it["level"]] > LEVEL_ORDER[overall]:
            overall = it["level"]

    counts = {k: sum(1 for it in items if it["level"] == k) for k in ("VERDE", "AMARILLO", "NARANJA", "ROJO")}
    return {
        "overall_level": overall,
        "overall_action": LEVEL_ACTIONS[overall],
        "counts": counts,
        "thresholds": {"inc_disp_mm": inc_d, "inc_vel_mm_day": inc_v, "pz_ru": pz_ru, "settle_mm": set_s},
        "items": items,
    }
