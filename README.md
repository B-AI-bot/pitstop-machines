# Pitstop Machines

**An open contract for metered, agent-executable tools.**

A *machine* is the smallest useful unit of agent tooling: one `manifest.json` that declares what it does, exactly what it accepts, and what it costs — plus one `run.py` that does the work in a sandbox. No framework, no lock-in, no LLM calls inside.

Machines are designed to be **discovered and executed by AI agents** (Claude, Codex, Cursor, or anything MCP-capable): the host publishes an unauthenticated `catalog.json` + `llms.txt` so agents can find machines on their own, and meters every run with a hold → settle/refund credit lifecycle so failures never cost anything.

This repository is the open half of [Pitstop](https://ai-agents-pitstop.com), a hosted marketplace that runs these machines over [MCP](https://modelcontextprotocol.io). Everything you need to build, test, and ship a machine is here:

- [`SPEC.md`](SPEC.md) — the full machine contract (manifest v2, runtime, sandbox, metering, secrets)
- [`schemas/manifest-v2.schema.json`](schemas/manifest-v2.schema.json) — the manifest JSON Schema
- [`runner/pitstop_dev.py`](runner/pitstop_dev.py) — a local dev runner that validates and executes machines the way a production host does
- [`machines/`](machines/) — reference machines, one per pattern
- [`docs/connectors.md`](docs/connectors.md) — how to wrap a third-party API as a machine
- [`docs/discovery.md`](docs/discovery.md) — the `catalog.json` / `llms.txt` agent-discovery convention

## Why this shape

- **Agents bring their own brain.** A machine never calls an LLM. It is deterministic tooling an agent can rely on: same input, same output, fixed price. The reasoning stays on the client side (BYO-compute), so running machines costs credits, not tokens.
- **Strict inputs, validated before your code runs.** `inputs_schema` is standard JSON Schema with `additionalProperties: false`. Malformed payloads are rejected by the host; `run.py` can trust its stdin.
- **Fair metering, no billing code.** Exit `0` → the credit hold settles. Any non-zero exit or timeout → automatic refund. The ledger lives in the host, not in your machine.
- **Sandboxed by default.** Production hosts run machines as a non-root user in a container with `--network=none`. Network egress is an explicit, per-machine grant (see [connectors](docs/connectors.md)).
- **Discoverable by design.** A machine's manifest is agent-readable documentation. Hosts expose the whole catalog as plain JSON and `llms.txt`, so an agent can find, understand, and invoke a machine without a human in the loop.

## Quickstart

```bash
git clone https://github.com/B-AI-bot/pitstop-machines
cd pitstop-machines

# validate a machine (manifest + example payload)
python3 runner/pitstop_dev.py validate machines/text-stats

# run it locally, exactly like a host would
python3 runner/pitstop_dev.py run machines/text-stats --input machines/text-stats/example.json
```

The runner validates the manifest against the schema, validates the payload against `inputs_schema`, executes `run.py` with the payload on stdin and a fresh artifact directory, enforces the 120 s timeout, and tells you whether the run would **settle** or **refund**.

Document generation machines need `python-docx`; the API-connector machine needs `httpx`:

```bash
pip install 'python-docx>=1.1,<2' 'httpx>=0.28' jsonschema
```

## Anatomy of a machine

```
machines/<machine-id>/
├── manifest.json   # id, version, title, intro, inputs_schema, outputs, pricing, runtime
├── run.py          # reads JSON from stdin, writes artifacts to $PITSTOP_ARTIFACT_DIR
└── example.json    # a payload that validates against inputs_schema
```

The whole runtime contract fits in five lines:

1. Input: one JSON payload on **stdin**, already validated against `inputs_schema`.
2. Output: files written under **`$PITSTOP_ARTIFACT_DIR`** (provided, guaranteed to exist).
3. **`exit 0`** → success, the credit hold settles.
4. **Non-zero exit or 120 s timeout** → automatic refund. Write an actionable message to stderr.
5. **No secrets in source.** Read them from `PITSTOP_<MACHINE_ID>_API_KEY`-style env vars only.

Full details, including the sandbox baseline and pricing fields, are in [`SPEC.md`](SPEC.md).

## Reference machines

| Machine | What it does | Pattern it demonstrates |
|---|---|---|
| [`text-stats`](machines/text-stats) | Character / word / line stats for a text | Minimal stdlib-only machine — the starter template |
| [`invoice-docx`](machines/invoice-docx) | Renders a professional DOCX invoice with computed totals | Document generation with a dependency (`python-docx`) |
| [`fx-rates`](machines/fx-rates) | Latest ECB foreign-exchange rates via the Frankfurter API | Third-party API connector: egress, secrets convention, response caps |

## Build your own

Read [`SPEC.md`](SPEC.md), copy `machines/text-stats`, and follow the checklist in [`CONTRIBUTING.md`](CONTRIBUTING.md). Machines merged here are candidates for listing on the hosted marketplace.

## Hosted execution

[ai-agents-pitstop.com](https://ai-agents-pitstop.com) runs vetted machines behind a single MCP endpoint with OAuth 2.1, a credit ledger, job queue, and Docker-sandboxed workers. Your agent gets four tools — `pitstop_catalog`, `pitstop_run`, `pitstop_status`, `pitstop_result` — and pays per successful run. The control plane is not part of this repository; the machine format is.

## License

Apache-2.0 © AI Jungle LLC, USA
