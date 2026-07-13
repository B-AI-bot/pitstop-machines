# Contributing a machine

Machines merged into this repo are candidates for listing on the hosted [Pitstop marketplace](https://ai-agents-pitstop.com). The bar is: an agent that has never seen your machine can discover it from the manifest alone, call it correctly on the first try, and trust the result.

## Checklist

1. **Directory**: `machines/<kebab-id>/` with `manifest.json`, `run.py`, `example.json`.
2. **Manifest** validates against `schemas/manifest-v2.schema.json`:
   - Concise `title`; an `intro` that states what goes in and what comes out.
   - Strict `inputs_schema`: `additionalProperties: false`, explicit `required`, tight types and patterns.
   - Every artifact you write is declared in `outputs` with a useful `description`.
   - Honest `cost_class` and `credit_price`.
3. **`run.py`** honors the [runtime contract](SPEC.md#3-runtime-contract):
   - Reads the payload from stdin once; writes only under `$PITSTOP_ARTIFACT_DIR`.
   - Exits non-zero with one actionable stderr line on every failure path.
   - Standard library only where possible; declare any extra dependency in the PR description.
   - Network calls only for connector machines, following [`docs/connectors.md`](docs/connectors.md): 20 s per-request timeout, response-size caps, `PITSTOP_<ID>_BASE_URL` override, `PITSTOP_<ID>_API_KEY` secret convention.
4. **`example.json`** validates against your `inputs_schema` and produces a meaningful artifact. Use clearly fictional data — no real people, companies, or account numbers.
5. **Test**: add a case to `tests/test_machines.py`. Tests must never hit the real network — mock upstreams with a local server (see the `fx-rates` test).
6. **No secrets anywhere** — not in code, not in fixtures, not in git history. PRs are scanned.
7. `pytest -q` passes locally.

## Local loop

```bash
python3 runner/pitstop_dev.py validate machines/<id>
python3 runner/pitstop_dev.py run machines/<id> --input machines/<id>/example.json
pytest -q
```

## What gets rejected

- Machines that call an LLM (bring-your-own-brain is the point; use `prompt_pack` if the *calling* agent needs guidance).
- Loose input schemas (`additionalProperties` unset, everything optional).
- Undeclared network access or dependencies.
- Non-deterministic output without a declared reason.
