import json
import os

from nethealth.cli import main

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
INTENT = os.path.join(ROOT, "intent.yml")
SAMPLES = os.path.join(ROOT, "sample_outputs")


def test_healthy_device_exits_zero(capsys):
    code = main(["--intent", INTENT, "--mock", SAMPLES, "--device", "core-rtr-01"])
    assert code == 0
    assert "Overall: OK" in capsys.readouterr().out


def test_lab_with_problems_exits_two_and_json(capsys):
    code = main(["--intent", INTENT, "--mock", SAMPLES, "--format", "json", "--only-problems"])
    assert code == 2
    data = json.loads(capsys.readouterr().out)
    assert data["overall"] == "CRIT"
    assert all(r["status"] != "OK" for r in data["results"])
    crit_items = {r["item"] for r in data["results"] if r["status"] == "CRIT"}
    assert crit_items == {"172.16.0.5", "172.16.0.9", "10.255.0.4"}


def test_missing_output_is_critical(tmp_path, capsys):
    (tmp_path / "core-rtr-01").mkdir()
    code = main(["--intent", INTENT, "--mock", str(tmp_path), "--device", "core-rtr-01"])
    assert code == 2
    assert "no BGP output collected" in capsys.readouterr().out
