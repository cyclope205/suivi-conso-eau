"""Tests de comportement de la carte avec Node (sautés si Node n'est pas installé)."""

import json
import shutil
import subprocess
from pathlib import Path

import pytest

from custom_components.suivi_conso_eau.csv_import import parse_csv
from custom_components.suivi_conso_eau.summary import build_summary

ROOT = Path(__file__).parent
CARD = ROOT.parent / "custom_components" / "suivi_conso_eau" / "www" / "suivi-conso-eau-card.js"
pytestmark = pytest.mark.skipif(shutil.which("node") is None, reason="Node.js absent")


def _run(script, tmp_path):
    summary = tmp_path / "summary.json"
    invoices = parse_csv(
        (ROOT / "fixtures" / "factures_fictives.csv").read_text(encoding="utf-8")
    ).invoices
    summary.write_text(json.dumps(build_summary(invoices), default=str), encoding="utf-8")
    out = subprocess.run(
        ["node", str(ROOT / "js" / script), str(CARD), str(summary)],
        capture_output=True,
        text=True,
        timeout=60,
    )
    assert out.returncode == 0, out.stderr
    assert "KO" not in out.stdout and "MANQUE" not in out.stdout, out.stdout
    return out.stdout


def test_card_renders_every_year(tmp_path):
    assert "RENDER_OK" in _run("card_render.js", tmp_path)


def test_card_refresh_behaviour(tmp_path):
    out = _run("card_behaviour.js", tmp_path)
    assert out.count("ok") >= 7
