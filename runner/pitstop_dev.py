"""Local dev runner for Pitstop machines.

Validates and executes a machine the way a production host does:
manifest checked against the v2 schema, payload checked against
inputs_schema, run.py executed with the payload on stdin, a fresh
artifact directory, and the 120 s timeout. Reports whether the run
would settle or refund.

Usage:
    python3 runner/pitstop_dev.py validate machines/<id>
    python3 runner/pitstop_dev.py run machines/<id> --input payload.json
    python3 runner/pitstop_dev.py run machines/<id> --input - < payload.json

Requires: jsonschema (pip install jsonschema)
"""

import argparse
import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

TIMEOUT_SECONDS = 120
REPO_ROOT = Path(__file__).resolve().parent.parent
SCHEMA_PATH = REPO_ROOT / "schemas" / "manifest-v2.schema.json"


def fail(message: str) -> "SystemExit":
    print(f"error: {message}", file=sys.stderr)
    return SystemExit(1)


def load_manifest(machine_dir: Path) -> dict:
    manifest_path = machine_dir / "manifest.json"
    if not manifest_path.is_file():
        raise fail(f"{manifest_path} not found")
    return json.loads(manifest_path.read_text())


def validate_machine(machine_dir: Path) -> dict:
    import jsonschema

    manifest = load_manifest(machine_dir)
    schema = json.loads(SCHEMA_PATH.read_text())
    jsonschema.validate(manifest, schema)

    if manifest["id"] != machine_dir.name:
        raise fail(f"manifest id {manifest['id']!r} != directory name {machine_dir.name!r}")

    entrypoint = machine_dir / manifest["runtime"]["entrypoint"]
    if not entrypoint.is_file():
        raise fail(f"entrypoint {entrypoint} not found")

    jsonschema.Draft202012Validator.check_schema(manifest["inputs_schema"])

    example_path = machine_dir / "example.json"
    if example_path.is_file():
        example = json.loads(example_path.read_text())
        jsonschema.validate(example, manifest["inputs_schema"])
        print(f"ok: {manifest['id']} v{manifest['version']} (manifest + example valid)")
    else:
        print(f"ok: {manifest['id']} v{manifest['version']} (manifest valid, no example.json)")
    return manifest


def run_machine(machine_dir: Path, payload: dict, artifact_dir: Path) -> int:
    import jsonschema

    manifest = validate_machine(machine_dir)
    jsonschema.validate(payload, manifest["inputs_schema"])

    machine_dir = machine_dir.resolve()
    artifact_dir = artifact_dir.resolve()
    artifact_dir.mkdir(parents=True, exist_ok=True)
    env = dict(os.environ, PITSTOP_ARTIFACT_DIR=str(artifact_dir))
    entrypoint = machine_dir / manifest["runtime"]["entrypoint"]

    try:
        proc = subprocess.run(
            [sys.executable, str(entrypoint)],
            input=json.dumps(payload),
            capture_output=True,
            text=True,
            timeout=TIMEOUT_SECONDS,
            env=env,
            cwd=machine_dir,
        )
    except subprocess.TimeoutExpired:
        print(f"TIMEOUT after {TIMEOUT_SECONDS}s -> would REFUND {manifest['credit_price']} credits")
        return 1

    if proc.stderr:
        print(proc.stderr.rstrip(), file=sys.stderr)

    artifacts = sorted(p.relative_to(artifact_dir) for p in artifact_dir.rglob("*") if p.is_file())
    if proc.returncode == 0:
        print(f"exit 0 -> would SETTLE {manifest['credit_price']} credits")
        declared = set(manifest["outputs"])
        for artifact in artifacts:
            marker = "" if str(artifact) in declared else "  (undeclared!)"
            print(f"  artifact: {artifact_dir / artifact}{marker}")
        missing = declared - {str(a) for a in artifacts}
        if missing:
            print(f"  warning: declared outputs not written: {sorted(missing)}")
    else:
        print(f"exit {proc.returncode} -> would REFUND {manifest['credit_price']} credits")
    return proc.returncode


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = parser.add_subparsers(dest="command", required=True)

    p_validate = sub.add_parser("validate", help="validate manifest and example payload")
    p_validate.add_argument("machine_dir", type=Path)

    p_run = sub.add_parser("run", help="validate then execute a machine")
    p_run.add_argument("machine_dir", type=Path)
    p_run.add_argument("--input", required=True, help="payload JSON file, or - for stdin")
    p_run.add_argument("--artifact-dir", type=Path, default=None, help="where to write artifacts (default: temp dir)")

    args = parser.parse_args()

    if args.command == "validate":
        validate_machine(args.machine_dir)
        return 0

    payload = json.load(sys.stdin) if args.input == "-" else json.loads(Path(args.input).read_text())
    artifact_dir = args.artifact_dir or Path(tempfile.mkdtemp(prefix="pitstop-artifacts-"))
    return run_machine(args.machine_dir, payload, artifact_dir)


if __name__ == "__main__":
    raise SystemExit(main())
