"""Servidor API REST (FastAPI) para Benchline Monitor (KLION / IncliNalysis / ASTM D6230):
CRUD de sitios instrumentados, presets, importación CSV de campañas de inclinómetro,
verificación QA normativa (/api/benchmarks/verify) y exportación PDF (3 plantillas) & Excel (5 hojas)."""

from __future__ import annotations

import csv
import io
from pathlib import Path
from typing import Any

from fastapi import FastAPI, File, HTTPException, Query, UploadFile
from fastapi.responses import FileResponse, Response
from fastapi.staticfiles import StaticFiles

from geomoni import __version__
from geomoni.config import static_dir
from geomoni.db.database import MonitorDB, build_presets
from geomoni.engine.inclinometer import solve_inclinometer
from geomoni.engine.piezometer import solve_piezometers
from geomoni.engine.settlement import solve_settlements
from geomoni.engine.tarp import evaluate_tarp
from geomoni.exports.reports import build_monitor_pdf, build_monitor_xlsx


def _run_all(site: dict[str, Any]) -> dict[str, Any]:
    inc_res = [solve_inclinometer(inc) for inc in (site.get("inclinometers") or [])]
    pz_res = solve_piezometers(site.get("piezometers") or [], site.get("rainfall") or [])
    set_res = solve_settlements(site.get("settlements") or [], span_l_m=float(site.get("settlement_span_m", 12.0)))
    tarp = evaluate_tarp(inc_res, pz_res, set_res, site.get("tarp_thresholds"))
    return {"inclinometers": inc_res, "piezometers": pz_res, "settlements": set_res, "tarp": tarp}


def create_app(db_file: Path | None = None) -> FastAPI:
    app = FastAPI(title="Benchline Monitor", version=__version__)
    db = MonitorDB(db_file)
    sdir = static_dir()
    app.mount("/static", StaticFiles(directory=str(sdir)), name="static")

    @app.get("/")
    def root() -> FileResponse:
        return FileResponse(str(sdir / "index.html"))

    @app.get("/api/health")
    def health() -> dict[str, Any]:
        return {"status": "ok", "app": "Benchline Monitor", "version": __version__}

    @app.get("/api/presets")
    def list_presets() -> dict[str, Any]:
        ps = build_presets()
        return {"presets": [{"key": k, "name": v["name"], "location": v["location"]} for k, v in ps.items()]}

    @app.post("/api/presets/{preset_key}")
    def load_preset(preset_key: str) -> dict[str, Any]:
        ps = build_presets()
        if preset_key not in ps:
            raise HTTPException(404, "Preset no encontrado")
        site = db.create_site(ps[preset_key])
        return {"site": site, "analysis": _run_all(site)}

    @app.get("/api/sites")
    def list_sites() -> dict[str, Any]:
        return {"sites": db.list_sites()}

    @app.get("/api/sites/{site_id}")
    def get_site(site_id: str) -> dict[str, Any]:
        site = db.get_site(site_id)
        if not site:
            raise HTTPException(404, "Sitio no encontrado")
        return {"site": site, "analysis": _run_all(site)}

    @app.post("/api/sites")
    def create_site(payload: dict[str, Any]) -> dict[str, Any]:
        site = db.create_site(payload)
        return {"site": site, "analysis": _run_all(site)}

    @app.put("/api/sites/{site_id}")
    def update_site(site_id: str, payload: dict[str, Any]) -> dict[str, Any]:
        site = db.update_site(site_id, payload)
        return {"site": site, "analysis": _run_all(site)}

    @app.delete("/api/sites/{site_id}")
    def delete_site(site_id: str) -> dict[str, Any]:
        if not db.delete_site(site_id):
            raise HTTPException(404, "Sitio no encontrado")
        return {"deleted": True}

    @app.post("/api/sites/{site_id}/analyze")
    def analyze_site(site_id: str, payload: dict[str, Any]) -> dict[str, Any]:
        site = db.update_site(site_id, payload)
        return {"site": site, "analysis": _run_all(site)}

    @app.post("/api/sites/{site_id}/import-inclinometer-csv")
    async def import_inclinometer_csv(
        site_id: str,
        inc_id: str = Query(default="INC-01"),
        date: str = Query(default="2026-05-01"),
        file: UploadFile = File(...),
    ) -> dict[str, Any]:
        """Importa campaña de inclinómetro CSV (columnas: depth_m, a0, a180, b0, b180) estilo RST/Sisgeo."""
        site = db.get_site(site_id)
        if not site:
            raise HTTPException(404, "Sitio no encontrado")
        text = (await file.read()).decode("utf-8-sig", errors="replace")
        reader = csv.DictReader(io.StringIO(text))
        readings = []
        for row in reader:
            norm = {k.strip().lower(): v.strip() for k, v in row.items() if k}
            if "depth_m" in norm or "depth" in norm:
                readings.append({
                    "depth_m": float(norm.get("depth_m") or norm.get("depth") or 0),
                    "a0": float(norm.get("a0", 0)),
                    "a180": float(norm.get("a180", 0)),
                    "b0": float(norm.get("b0", 0)),
                    "b180": float(norm.get("b180", 0)),
                })
        if len(readings) < 3:
            raise HTTPException(400, "CSV inválido: se requieren columnas depth_m, a0, a180, b0, b180 (mínimo 3 filas).")
        incs = site.get("inclinometers") or []
        target = next((x for x in incs if x.get("id") == inc_id), incs[0] if incs else None)
        if not target:
            raise HTTPException(404, "Inclinómetro no encontrado")
        target.setdefault("epochs", []).append({"date": date[:10], "label": f"CSV {date[:10]}", "readings": readings})
        saved = db.update_site(site_id, site)
        return {"imported_rows": len(readings), "site": saved, "analysis": _run_all(saved)}

    @app.get("/api/sites/{site_id}/export/pdf")
    def export_pdf(site_id: str, template: str | None = Query(default=None), inline: int = Query(default=0)) -> Response:
        site = db.get_site(site_id)
        if not site:
            raise HTTPException(404, "Sitio no encontrado")
        pdf_bytes = build_monitor_pdf(site, _run_all(site), template=template)
        disp = "inline" if inline else "attachment"
        return Response(
            content=pdf_bytes,
            media_type="application/pdf",
            headers={"Content-Disposition": f'{disp}; filename="Benchline_Monitor_{site_id}.pdf"'},
        )

    @app.get("/api/sites/{site_id}/export/xlsx")
    def export_xlsx(site_id: str) -> Response:
        site = db.get_site(site_id)
        if not site:
            raise HTTPException(404, "Sitio no encontrado")
        return Response(
            content=build_monitor_xlsx(site, _run_all(site)),
            media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            headers={"Content-Disposition": f'attachment; filename="Benchline_Monitor_{site_id}.xlsx"'},
        )

    @app.get("/api/benchmarks/verify")
    def verify_benchmarks() -> dict[str, Any]:
        """4 casos analíticos de verificación normativa (ASTM D6230, Bias-Shift IncliNalysis, VW Piezometer, Asaoka 1978)."""
        # 1. ASTM D6230: paso L=500mm, K=25000 (0.02 mm/u), 4 profundidades con ΔA = +50 u cada uno -> ΣΔA = 4 * 1.0 = 4.00 mm
        inc_test = {
            "id": "QA-INC", "probe_constant": 25000.0, "gauge_length_mm": 500.0, "azimuth_a_deg": 0.0, "fixity": "bottom",
            "epochs": [
                {"date": "2026-01-01", "readings": [{"depth_m": z, "a0": 10.0, "a180": -10.0, "b0": 0, "b180": 0} for z in (0.5, 1.0, 1.5, 2.0)]},
                {"date": "2026-01-11", "readings": [{"depth_m": z, "a0": 60.0, "a180": -60.0, "b0": 0, "b180": 0} for z in (0.5, 1.0, 1.5, 2.0)]},
            ],
        }
        r_inc = solve_inclinometer(inc_test)
        b1_ok = abs(r_inc["latest_top_mm"] - 4.00) < 0.01 and r_inc["latest_checksum_status"] == "OK"

        # 2. IncliNalysis Bias-Shift: añade sesgo uniforme +25 u (0.5 mm/intervalo) y corrige con manual bias_correction -> vuelve a 4.00 mm
        inc_bias = {
            "id": "QA-BIAS", "probe_constant": 25000.0, "gauge_length_mm": 500.0, "azimuth_a_deg": 0.0, "fixity": "bottom",
            "epochs": [
                {"date": "2026-01-01", "readings": [{"depth_m": z, "a0": 0, "a180": 0, "b0": 0, "b180": 0} for z in (0.5, 1.0, 1.5, 2.0)]},
                {
                    "date": "2026-01-11",
                    "bias_correction": {"enabled": True, "shift_depth_m": 2.0, "delta_a_units": 25.0, "delta_b_units": 0.0},
                    "readings": [{"depth_m": z, "a0": 75.0, "a180": -75.0, "b0": 0, "b180": 0} for z in (0.5, 1.0, 1.5, 2.0)],
                },
            ],
        }
        r_bias = solve_inclinometer(inc_bias)
        b2_ok = abs(r_bias["latest_top_mm"] - 4.00) < 0.01 and r_bias["epochs"][1]["bias_applied"] is True

        # 3. Piezómetro VW (G=0.05, R0=8500, R=7500 -> u = 50.0 kPa, hw = 5.10 m)
        pz_t = solve_piezometers([{
            "id": "QA-PZ", "type": "vw", "surface_elev_m": 100.0, "tip_depth_m": 10.0, "gamma_soil_kn_m3": 20.0,
            "gauge_factor_g": 0.05, "r0_digits": 8500.0, "t0_c": 20.0, "thermal_k": 0.0, "pbar0_kpa": 100.0,
            "readings": [{"date": "2026-01-01", "digits": 7500.0, "temp_c": 20.0, "pbar_kpa": 100.0}],
        }])
        u_calc = pz_t["piezometers"][0]["latest_u_kpa"]
        ru_calc = pz_t["piezometers"][0]["latest_ru"]
        b3_ok = abs(u_calc - 50.0) < 0.05 and abs(ru_calc - 0.250) < 0.002

        # 4. Consolidación Asaoka exacta: S(t) = 100 * (1 - exp(-0.04 * t)) -> S_inf = 100.0 mm
        import math
        s_recs = [{"date": f"2026-01-{1 + i * 4:02d}", "settlement_mm": round(100.0 * (1.0 - math.exp(-0.04 * i * 4)), 4)} for i in range(7)]
        r_set = solve_settlements([{"id": "QA-CA", "readings": s_recs}])
        s_inf = r_set["sensors"][0]["asaoka"]["s_inf_mm"]
        b4_ok = s_inf is not None and abs(s_inf - 100.0) < 0.5

        benchmarks = [
            {"id": "ASTM-D6230-INC", "case": "Reduccion A0/A180 y suma acumulada (K=25000, L=500mm)", "ref": "4.00 mm · Checksum OK", "calc": f"{r_inc['latest_top_mm']:.2f} mm · {r_inc['latest_checksum_status']}", "pass": b1_ok},
            {"id": "INCLINALYSIS-BIAS", "case": "Correccion Bias-Shift Mikkelsen (+25 u sesgo sistematico)", "ref": "4.00 mm corregido", "calc": f"{r_bias['latest_top_mm']:.2f} mm corregido", "pass": b2_ok},
            {"id": "VW-PIEZOMETER", "case": "Piezometro Cuerda Vibrante (G=0.05, dR=1000 -> u, ru)", "ref": "u=50.0 kPa · ru=0.250", "calc": f"u={u_calc:.1f} kPa · ru={ru_calc:.3f}", "pass": b3_ok},
            {"id": "ASAOKA-1978", "case": "Regresion consolidacion Asaoka S(t)=100*(1-e^-0.04t)", "ref": "S_inf = 100.0 mm", "calc": f"S_inf = {s_inf} mm", "pass": b4_ok},
        ]
        return {"all_passed": all(b["pass"] for b in benchmarks), "benchmarks": benchmarks}

    return app
