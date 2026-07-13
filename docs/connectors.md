# Connector pattern: wrapping a third-party API as a machine

A *connector* is a machine that wraps an external API or dataset so agents can consume it as a priced, schema-validated tool. The wrapper stays thin and auditable; the host's job lifecycle (hold → run → settle/refund) applies unchanged, so a failed upstream call never costs the caller anything.

The reference implementation is [`machines/fx-rates`](../machines/fx-rates), which wraps the Frankfurter API (ECB exchange rates).

## Rules

- **Strict input schema.** The connector's `inputs_schema` is tighter than the upstream API's: `additionalProperties: false`, explicit patterns (e.g. `^[A-Z]{3}$` for currency codes). The machine, not the upstream, defines the contract.
- **Timeouts and caps.** 20 s per-request timeout, cap response sizes (the reference caps at ~1 MB), validate the response shape before writing artifacts.
- **Base-URL override.** Support `PITSTOP_<ID>_BASE_URL` so tests can point the connector at a local mock — connector tests must never hit the real network.
- **Secrets convention.** Support `PITSTOP_<ID>_API_KEY` even if the upstream doesn't require auth today: if present, forward it (commonly `Authorization: Bearer`). Never hard-code a key; never write one to artifacts.
- **Explicit errors.** Every failure path (HTTP error, bad JSON, missing fields, oversized response) exits non-zero with one actionable stderr line. That line is what the calling agent sees.
- **Normalize the output.** Write a stable, documented artifact shape rather than passing the upstream response through verbatim — upstreams change; your `outputs` contract shouldn't.

## Egress is an explicit grant

The production sandbox default is **no network** (`--network=none`). A connector must declare its upstream so the host can grant destination-scoped egress to that machine only — document generators and pure-compute machines stay fully sandboxed. When contributing a connector, state in the PR:

- the upstream host(s) it calls,
- the auth model (none / API key / OAuth),
- expected response sizes and rate limits.

## Checklist

1. `manifest.json` — strict schema, honest `credit_price`, `execution: "remote"`.
2. `run.py` — stdin payload, `$PITSTOP_ARTIFACT_DIR`, `httpx` (or stdlib) with timeout, size cap, shape validation, base-URL and API-key env vars.
3. `example.json` — a real-shaped payload with fictional values.
4. Test with a local mock server (see `tests/test_machines.py::test_fx_rates_with_mock_upstream`).
