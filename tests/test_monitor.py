"""Pruebas automatizadas de Benchline Monitor (ASTM D6230, Bias-Shift IncliNalysis, VW, Asaoka, TARP, PDF/XLSX)."""

from __future__ import annotations

import io
from pathlib import Path

from fastapi.testclient import TestClient
from openpyxl import load_workbook
from pypdf import PdfReader

from geomoni import __version__
from geomoni.api.server import create_app


def test_monitor_benchmarks_and_health(tmp_path: Path) -> None:
    app = create_app(tmp_path / "mon_test.db")
    client = TestClient(app)

    h = client.get("/api/health")
    assert h.status_code == 200
    assert h.json()["version"] == __version__

    qa = client.get("/api/benchmarks/verify")
    assert qa.status_code == 200
    body = qa.json()
    assert body["all_passed"] is True, body
    assert len(body["benchmarks"]) == 4


def test_monitor_exports_and_csv_import(tmp_path: Path) -> None:
    app = create_app(tmp_path / "mon_exp.db")
    client = TestClient(app)

    sites = client.get("/api/sites").json()["sites"]
    sid = sites[0]["id"]

    for tpl, exp_pages in [("boletin_auscultacion_klion", 2), ("informe_inclinometro_astm", 1), ("resumen_tarp", 1)]:
        rp = client.get(f"/api/sites/{sid}/export/pdf?template={tpl}&inline=1")
        assert rp.status_code == 200 and rp.content.startswith(b"%PDF-")
        reader = PdfReader(io.BytesIO(rp.content))
        assert len(reader.pages) == exp_pages, f"{tpl} expected {exp_pages}, got {len(reader.pages)}"

    rx = client.get(f"/api/sites/{sid}/export/xlsx")
    assert rx.status_code == 200
    wb = load_workbook(io.BytesIO(rx.content), data_only=False)
    assert set(wb.sheetnames) == {
        "Resumen_TARP", "Inclinometro_ASTM_D6230", "Piezometros_VW",
        "Asentamientos_Asaoka", "Lluvia_Antecedente",
    }
    assert "=0.5*(B6-C6)*$F$3" in str(wb["Inclinometro_ASTM_D6230"]["F6"].value)
    assert "=B6+C6" in str(wb["Inclinometro_ASTM_D6230"]["H6"].value)

    # Importar campaña CSV inclinómetro
    csv_text = "depth_m,a0,a180,b0,b180\n0.5,55,-45,10,-12\n1.0,62,-50,12,-14\n1.5,58,-46,11,-13\n"
    imp = client.post(
        f"/api/sites/{sid}/import-inclinometer-csv?inc_id=INC-01&date=2026-05-05",
        files={"file": ("camp.csv", csv_text.encode("utf-8"), "text/csv")},
    )
    assert imp.status_code == 200 and imp.json()["imported_rows"] == 3
