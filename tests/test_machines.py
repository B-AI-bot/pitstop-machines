import json
import subprocess
import sys
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

import jsonschema
import pytest

REPO_ROOT = Path(__file__).resolve().parent.parent
SCHEMA = json.loads((REPO_ROOT / "schemas" / "manifest-v2.schema.json").read_text())
MACHINE_DIRS = sorted(p for p in (REPO_ROOT / "machines").iterdir() if p.is_dir())
RUNNER = REPO_ROOT / "runner" / "pitstop_dev.py"


def run_machine(machine_dir: Path, payload: dict, artifact_dir: Path, env: dict | None = None) -> subprocess.CompletedProcess:
    import os

    full_env = dict(os.environ, PITSTOP_ARTIFACT_DIR=str(artifact_dir))
    if env:
        full_env.update(env)
    return subprocess.run(
        [sys.executable, str(machine_dir / "run.py")],
        input=json.dumps(payload),
        capture_output=True,
        text=True,
        timeout=120,
        env=full_env,
        cwd=machine_dir,
    )


@pytest.mark.parametrize("machine_dir", MACHINE_DIRS, ids=lambda p: p.name)
def test_manifest_valid(machine_dir: Path) -> None:
    manifest = json.loads((machine_dir / "manifest.json").read_text())
    jsonschema.validate(manifest, SCHEMA)
    assert manifest["id"] == machine_dir.name
    assert (machine_dir / manifest["runtime"]["entrypoint"]).is_file()
    jsonschema.Draft202012Validator.check_schema(manifest["inputs_schema"])


@pytest.mark.parametrize("machine_dir", MACHINE_DIRS, ids=lambda p: p.name)
def test_example_payload_valid(machine_dir: Path) -> None:
    manifest = json.loads((machine_dir / "manifest.json").read_text())
    example = json.loads((machine_dir / "example.json").read_text())
    jsonschema.validate(example, manifest["inputs_schema"])


def test_text_stats(tmp_path: Path) -> None:
    machine = REPO_ROOT / "machines" / "text-stats"
    example = json.loads((machine / "example.json").read_text())
    proc = run_machine(machine, example, tmp_path)
    assert proc.returncode == 0, proc.stderr
    stats = json.loads((tmp_path / "stats.json").read_text())
    assert stats["words"] > 0
    assert stats["lines"] == 3
    assert len(stats["top_words"]) <= example["top_words"]


def test_invoice_docx(tmp_path: Path) -> None:
    machine = REPO_ROOT / "machines" / "invoice-docx"
    example = json.loads((machine / "example.json").read_text())
    proc = run_machine(machine, example, tmp_path)
    assert proc.returncode == 0, proc.stderr
    artifact = tmp_path / "invoice.docx"
    assert artifact.is_file()
    assert artifact.stat().st_size > 1000


def test_fx_rates_with_mock_upstream(tmp_path: Path) -> None:
    class MockFrankfurter(BaseHTTPRequestHandler):
        def do_GET(self) -> None:
            body = json.dumps(
                {"base": "EUR", "date": "2026-07-01", "rates": {"USD": 1.08, "GBP": 0.85, "JPY": 168.4}}
            ).encode()
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def log_message(self, *args: object) -> None:
            pass

    server = HTTPServer(("127.0.0.1", 0), MockFrankfurter)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        machine = REPO_ROOT / "machines" / "fx-rates"
        example = json.loads((machine / "example.json").read_text())
        proc = run_machine(
            machine,
            example,
            tmp_path,
            env={"PITSTOP_FXRATES_BASE_URL": f"http://127.0.0.1:{server.server_port}/v1/latest"},
        )
        assert proc.returncode == 0, proc.stderr
        rates = json.loads((tmp_path / "rates.json").read_text())
        assert rates["base"] == "EUR"
        assert set(rates["rates"]) == {"USD", "GBP", "JPY"}
    finally:
        server.shutdown()


def test_runner_validate_all() -> None:
    for machine_dir in MACHINE_DIRS:
        proc = subprocess.run(
            [sys.executable, str(RUNNER), "validate", str(machine_dir)],
            capture_output=True,
            text=True,
            timeout=60,
        )
        assert proc.returncode == 0, f"{machine_dir.name}: {proc.stderr}"
