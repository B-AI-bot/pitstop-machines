import json
import os
import sys
from pathlib import Path

import httpx


def main() -> int:
    payload = json.load(sys.stdin)
    artifact_dir = Path(os.environ["PITSTOP_ARTIFACT_DIR"])
    artifact_dir.mkdir(parents=True, exist_ok=True)

    base = payload["base"].upper()
    symbols = payload.get("symbols")
    if symbols:
        symbols = [s.upper() for s in symbols]

    base_url = os.environ.get(
        "PITSTOP_FXRATES_BASE_URL", "https://api.frankfurter.dev/v1/latest"
    )
    params = {"base": base}
    if symbols:
        params["symbols"] = ",".join(symbols)

    headers = {}
    api_key = os.environ.get("PITSTOP_FXRATES_API_KEY")
    if api_key:
        headers["Authorization"] = f"Bearer {api_key}"

    try:
        with httpx.Client(timeout=20.0, follow_redirects=True) as client:
            resp = client.get(base_url, params=params, headers=headers)
            resp.raise_for_status()
            # Cap response size ~1MB
            if len(resp.content) > 1_000_000:
                print("Response too large", file=sys.stderr)
                return 1
            data = resp.json()
    except httpx.HTTPError as exc:
        print(f"HTTP error: {exc}", file=sys.stderr)
        return 1
    except json.JSONDecodeError as exc:
        print(f"Invalid JSON response: {exc}", file=sys.stderr)
        return 1
    except Exception as exc:
        print(f"Request failed: {exc}", file=sys.stderr)
        return 1

    if "rates" not in data:
        print("Response missing 'rates' key", file=sys.stderr)
        return 1

    out = {"base": data.get("base", base), "date": data.get("date"), "rates": data["rates"]}
    (artifact_dir / "rates.json").write_text(json.dumps(out, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())