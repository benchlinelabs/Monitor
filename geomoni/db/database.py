"""Base de datos SQLite y presets realistas de auscultación geotécnica (KLION / IncliNalysis) para Benchline Monitor."""

from __future__ import annotations

import json
import math
import sqlite3
import uuid
from datetime import datetime
from pathlib import Path
from typing import Any

from geomoni.config import db_path as default_db_path


def _gen_inclinometer_epochs(
    max_depth: float,
    shear_z: float,
    dates: list[str],
    peak_disps_mm: list[float],
    bias_shift_epoch_idx: int | None = None,
    bias_units: float = 0.0,
) -> list[dict[str, Any]]:
    """Genera campañas sintéticas realistas A0/A180/B0/B180 (K=25000, L=500mm -> 0.02 mm/u)
    con zona de cizalla en shear_z y un sesgo controlado en una campaña para demostrar IncliNalysis."""
    depths = [round(0.5 * i, 1) for i in range(1, int(max_depth * 2) + 1)]
    scale = 500.0 / 25000.0  # 0.02 mm/unit
    epochs = []
    # Desviación inicial del ducto (perfil base realista)
    base_a_u = [round(120.0 * math.sin(z * 0.25) + 45.0, 1) for z in depths]
    base_b_u = [round(-85.0 * math.cos(z * 0.20) + 20.0, 1) for z in depths]

    for e_idx, (dt, p_mm) in enumerate(zip(dates, peak_disps_mm)):
        readings = []
        # Perfil incremental gaussiano concentrado en shear_z
        weights = [math.exp(-0.5 * ((z - shear_z) / 1.15) ** 2) for z in depths]
        w_sum = sum(weights) or 1.0
        for zi, z in enumerate(depths):
            # Desplazamiento incremental real en eje A (~92%) y B (~38%)
            da_mm = p_mm * (weights[zi] / w_sum) * 0.92
            db_mm = p_mm * (weights[zi] / w_sum) * 0.38
            da_u = base_a_u[zi] + da_mm / scale
            db_u = base_b_u[zi] + db_mm / scale
            # Añadir bias-shift sistemático en una época específica (ej. cambio de sonda / golpe)
            bs_a = bias_units if (bias_shift_epoch_idx == e_idx) else 0.0
            chk_a = 12.0 + 4.0 * math.sin(z + e_idx) + (28.0 if bias_shift_epoch_idx == e_idx else 0.0)
            chk_b = -8.0 + 3.5 * math.cos(z + e_idx)
            # A0 - A180 = 2 * (da_u + bs_a), A0 + A180 = chk_a
            a0 = (da_u + bs_a) + 0.5 * chk_a
            a180 = -(da_u + bs_a) + 0.5 * chk_a
            b0 = db_u + 0.5 * chk_b
            b180 = -db_u + 0.5 * chk_b
            readings.append({
                "depth_m": z,
                "a0": round(a0, 1), "a180": round(a180, 1),
                "b0": round(b0, 1), "b180": round(b180, 1),
            })
        ep: dict[str, Any] = {
            "date": dt,
            "label": "Lectura Cero (Base)" if e_idx == 0 else f"Campaña {e_idx} ({dt})",
            "readings": readings,
        }
        if bias_shift_epoch_idx == e_idx and abs(bias_units) > 0:
            ep["bias_correction"] = {
                "enabled": False,
                "shift_depth_m": max_depth,
                "delta_a_units": bias_units,
                "delta_b_units": 0.0,
            }
        epochs.append(ep)
    return epochs


def _default_report_config(code: str, location: str, client: str) -> dict[str, Any]:
    return {
        "company_name": "Benchline Auscultacion",
        "client_name": client,
        "project_code": code,
        "location": location,
        "revision": "Rev. 0",
        "template_style": "boletin_auscultacion_klion",
        "engineer_name": "Ing. Instrumentacion Geotecnica",
        "reviewer_name": "Dir. Geotecnia MP 25202",
        "approver_name": "Gerencia de Operacion Vial",
        "notes": "Boletin de auscultacion procesado conforme a ASTM D6230 (Inclinometros), protocolo KLION TARP y calibracion vigente de sensores de cuerda vibrante.",
        "logo_company_b64": "",
        "logo_client_b64": "",
        "sig_operator_b64": "",
        "sig_reviewer_b64": "",
        "sig_approver_b64": "",
    }


def build_presets() -> dict[str, dict[str, Any]]:
    dates_inc = ["2026-01-10", "2026-02-05", "2026-03-02", "2026-03-22", "2026-04-08", "2026-04-20"]
    dates_rain = [
        "2026-01-10", "2026-01-24", "2026-02-05", "2026-02-19", "2026-03-02",
        "2026-03-14", "2026-03-22", "2026-04-01", "2026-04-08", "2026-04-14", "2026-04-20",
    ]
    rain_mm = [4.0, 12.5, 8.0, 26.0, 34.0, 18.0, 52.0, 41.0, 68.5, 48.0, 62.0]
    rainfall = [{"date": d, "rain_mm": v} for d, v in zip(dates_rain, rain_mm)]

    return {
        "talud_via_llano_auscultacion": {
            "key": "talud_via_llano_auscultacion",
            "name": "Talud K58 Corredor Bogotá-Villavicencio — Red KLION / IncliNalysis",
            "client": "Concesión Vial de los Llanos",
            "location": "Guayabetal, Cundinamarca — PR 58+200",
            "crs": "EPSG:4326",
            "site_lat": 4.2168,
            "site_lon": -73.8165,
            "inclinometers": [
                {
                    "id": "INC-01",
                    "name": "INC-01 Corona Talud (Cizalla 10.5 m)",
                    "lat": 4.2173, "lon": -73.8168,
                    "probe_constant": 25000.0, "gauge_length_mm": 500.0,
                    "azimuth_a_deg": 145.0, "fixity": "bottom", "checksum_limit": 50.0,
                    "auto_bias_correction": True,
                    "epochs": _gen_inclinometer_epochs(
                        max_depth=18.0, shear_z=10.5, dates=dates_inc,
                        peak_disps_mm=[0.0, 4.2, 10.5, 18.6, 28.4, 38.2],
                        bias_shift_epoch_idx=3, bias_units=22.0,
                    ),
                },
                {
                    "id": "INC-02",
                    "name": "INC-02 Berma Intermedia (Estable)",
                    "lat": 4.2164, "lon": -73.8161,
                    "probe_constant": 25000.0, "gauge_length_mm": 500.0,
                    "azimuth_a_deg": 145.0, "fixity": "bottom", "checksum_limit": 50.0,
                    "auto_bias_correction": False,
                    "epochs": _gen_inclinometer_epochs(
                        max_depth=15.0, shear_z=8.0, dates=dates_inc,
                        peak_disps_mm=[0.0, 1.5, 3.1, 4.8, 6.2, 7.6],
                    ),
                },
            ],
            "piezometers": [
                {
                    "id": "PZ-VW-01", "name": "Piezómetro VW-01 (Plano de Falla -11 m)", "type": "vw",
                    "lat": 4.2171, "lon": -73.8166, "surface_elev_m": 1245.0, "tip_depth_m": 11.5,
                    "gamma_soil_kn_m3": 19.2, "gauge_factor_g": 0.045, "poly_a": 0.0,
                    "r0_digits": 8600.0, "t0_c": 18.0, "thermal_k": 0.025, "pbar0_kpa": 87.5,
                    "readings": [
                        {"date": d, "digits": round(8600.0 - u / 0.045, 1), "temp_c": 18.2, "pbar_kpa": 87.5}
                        for d, u in zip(dates_rain, [32, 36, 35, 44, 52, 48, 66, 62, 78, 74, 83])
                    ],
                },
                {
                    "id": "PZ-VW-02", "name": "Piezómetro VW-02 (Pie de Talud -8 m)", "type": "vw",
                    "lat": 4.2161, "lon": -73.8159, "surface_elev_m": 1218.0, "tip_depth_m": 8.0,
                    "gamma_soil_kn_m3": 19.0, "gauge_factor_g": 0.042, "poly_a": 0.0,
                    "r0_digits": 8420.0, "t0_c": 18.5, "thermal_k": 0.022, "pbar0_kpa": 87.8,
                    "readings": [
                        {"date": d, "digits": round(8420.0 - u / 0.042, 1), "temp_c": 18.6, "pbar_kpa": 87.8}
                        for d, u in zip(dates_rain, [18, 20, 19, 25, 29, 27, 36, 34, 42, 40, 44])
                    ],
                },
            ],
            "settlements": [
                {
                    "id": "CA-01", "name": "Celda Asentamiento Terraplén Norte",
                    "lat": 4.2169, "lon": -73.8162,
                    "readings": [
                        {"date": d, "settlement_mm": s}
                        for d, s in zip(dates_rain, [0.0, 6.2, 11.4, 15.8, 19.6, 22.8, 25.4, 27.6, 29.4, 30.8, 32.0])
                    ],
                },
                {
                    "id": "CA-02", "name": "Celda Asentamiento Terraplén Sur",
                    "lat": 4.2166, "lon": -73.8164,
                    "readings": [
                        {"date": d, "settlement_mm": s}
                        for d, s in zip(dates_rain, [0.0, 3.8, 7.1, 10.0, 12.5, 14.7, 16.5, 18.0, 19.2, 20.1, 20.9])
                    ],
                },
            ],
            "settlement_span_m": 12.0,
            "rainfall": rainfall,
            "tarp_thresholds": {
                "inc_disp_mm": {"yellow": 15.0, "orange": 30.0, "red": 50.0},
                "inc_vel_mm_day": {"yellow": 0.5, "orange": 1.2, "red": 2.5},
                "pz_ru": {"yellow": 0.28, "orange": 0.36, "red": 0.48},
                "settle_mm": {"yellow": 25.0, "orange": 50.0, "red": 80.0},
            },
            "report_config": _default_report_config("MON-2026-K58", "Guayabetal — PR 58+200", "Concesión Vial de los Llanos"),
        },
        "terraplen_sabana_consolidacion": {
            "key": "terraplen_sabana_consolidacion",
            "name": "Terraplén de Precarga Sabana de Bogotá — Consolidación Asaoka",
            "client": "IDU / Infraestructura Sabana",
            "location": "Bogotá D.C. — Suba / Río Bogotá",
            "crs": "EPSG:4326",
            "site_lat": 4.7425,
            "site_lon": -74.1120,
            "inclinometers": [
                {
                    "id": "INC-P1", "name": "INC-P1 Pie de Terraplén (Arcilla Blanda)",
                    "lat": 4.7428, "lon": -74.1123,
                    "probe_constant": 25000.0, "gauge_length_mm": 500.0,
                    "azimuth_a_deg": 90.0, "fixity": "bottom", "checksum_limit": 50.0,
                    "auto_bias_correction": False,
                    "epochs": _gen_inclinometer_epochs(
                        max_depth=16.0, shear_z=6.5, dates=dates_inc,
                        peak_disps_mm=[0.0, 4.5, 8.2, 11.0, 12.9, 14.1],
                    ),
                },
            ],
            "piezometers": [
                {
                    "id": "PZ-01", "name": "Piezómetro VW Centro Precarga (-9 m)", "type": "vw",
                    "lat": 4.7424, "lon": -74.1118, "surface_elev_m": 2548.0, "tip_depth_m": 9.0,
                    "gamma_soil_kn_m3": 16.5, "gauge_factor_g": 0.040, "poly_a": 0.0,
                    "r0_digits": 8500.0, "t0_c": 14.0, "thermal_k": 0.02, "pbar0_kpa": 75.2,
                    "readings": [
                        {"date": d, "digits": round(8500.0 - u / 0.040, 1), "temp_c": 14.2, "pbar_kpa": 75.2}
                        for d, u in zip(dates_rain, [42, 68, 63, 58, 54, 50, 47, 44, 42, 40, 39])
                    ],
                },
            ],
            "settlements": [
                {
                    "id": "CA-C1", "name": "Celda Central Terraplén (Precarga 5 m)",
                    "lat": 4.7425, "lon": -74.1119,
                    "readings": [
                        {"date": d, "settlement_mm": s}
                        for d, s in zip(dates_rain, [0.0, 18.0, 33.5, 46.8, 58.0, 67.4, 75.2, 81.6, 86.9, 91.2, 94.6])
                    ],
                },
                {
                    "id": "CA-B1", "name": "Celda Borde Terraplén",
                    "lat": 4.7422, "lon": -74.1124,
                    "readings": [
                        {"date": d, "settlement_mm": s}
                        for d, s in zip(dates_rain, [0.0, 10.5, 19.6, 27.5, 34.1, 39.6, 44.2, 48.0, 51.1, 53.6, 55.6])
                    ],
                },
            ],
            "settlement_span_m": 15.0,
            "rainfall": rainfall,
            "tarp_thresholds": {
                "inc_disp_mm": {"yellow": 20.0, "orange": 35.0, "red": 55.0},
                "inc_vel_mm_day": {"yellow": 0.6, "orange": 1.5, "red": 3.0},
                "pz_ru": {"yellow": 0.35, "orange": 0.50, "red": 0.65},
                "settle_mm": {"yellow": 60.0, "orange": 110.0, "red": 160.0},
            },
            "report_config": _default_report_config("MON-2026-SAB", "Bogotá D.C. — Suba", "IDU / Infraestructura Sabana"),
        },
    }


class MonitorDB:
    def __init__(self, path: Path | None = None) -> None:
        self.path = Path(path) if path else default_db_path()
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self._init_schema()
        if not self.list_sites():
            for preset in build_presets().values():
                self.create_site(preset)

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(str(self.path))
        conn.row_factory = sqlite3.Row
        return conn

    def _init_schema(self) -> None:
        with self._connect() as conn:
            conn.execute("""
                CREATE TABLE IF NOT EXISTS sites (
                    id TEXT PRIMARY KEY,
                    name TEXT NOT NULL,
                    client TEXT DEFAULT '',
                    location TEXT DEFAULT '',
                    payload TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                )
            """)
            conn.commit()

    def list_sites(self) -> list[dict[str, Any]]:
        with self._connect() as conn:
            rows = conn.execute("SELECT id, name, client, location, updated_at FROM sites ORDER BY updated_at DESC").fetchall()
            return [dict(r) for r in rows]

    def get_site(self, site_id: str) -> dict[str, Any] | None:
        with self._connect() as conn:
            row = conn.execute("SELECT payload, updated_at FROM sites WHERE id = ?", (site_id,)).fetchone()
            if not row:
                return None
            d = json.loads(row["payload"])
            d["id"] = site_id
            d["updated_at"] = row["updated_at"]
            return d

    def create_site(self, payload: dict[str, Any]) -> dict[str, Any]:
        sid = payload.get("id") or f"mon_{uuid.uuid4().hex[:8]}"
        now = datetime.now().isoformat(timespec="seconds")
        clean = dict(payload)
        clean["id"] = sid
        clean.setdefault("name", "Nuevo Sitio de Auscultación")
        clean.setdefault("client", "")
        clean.setdefault("location", "")
        with self._connect() as conn:
            conn.execute(
                "INSERT OR REPLACE INTO sites (id, name, client, location, payload, updated_at) VALUES (?, ?, ?, ?, ?, ?)",
                (sid, clean["name"], clean["client"], clean["location"], json.dumps(clean, ensure_ascii=False), now),
            )
            conn.commit()
        clean["updated_at"] = now
        return clean

    def update_site(self, site_id: str, payload: dict[str, Any]) -> dict[str, Any]:
        payload = dict(payload)
        payload["id"] = site_id
        return self.create_site(payload)

    def delete_site(self, site_id: str) -> bool:
        with self._connect() as conn:
            cur = conn.execute("DELETE FROM sites WHERE id = ?", (site_id,))
            conn.commit()
            return cur.rowcount > 0
