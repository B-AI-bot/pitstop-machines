# Machine Contract — v2

This document is the normative contract between a **machine** (the code in `machines/<id>/`) and a **host** (anything that executes machines: the local dev runner in this repo, or a production control plane with a credit ledger and sandboxed workers).

## 1. Layout

A machine is a directory:

```
machines/<machine-id>/
├── manifest.json   # required — validated against schemas/manifest-v2.schema.json
├── run.py          # required — the entrypoint declared in manifest.runtime
└── example.json    # required in this repo — a payload that validates against inputs_schema
```

`<machine-id>` is kebab-case (`^[a-z0-9]+(?:-[a-z0-9]+)*$`) and must equal `manifest.id`.

## 2. Manifest (v2)

The manifest is the machine's public interface: agents read it to decide whether and how to call the machine. It is validated against [`schemas/manifest-v2.schema.json`](schemas/manifest-v2.schema.json).

| Field | Type | Meaning |
|---|---|---|
| `id` | string | Kebab-case identifier, unique within a catalog. |
| `version` | string | Semver `MAJOR.MINOR.PATCH`. Bump on any behavior change. |
| `title` | string | Short human/agent-facing name. |
| `intro` | string | One or two sentences: what the machine does and what it returns. Agents rely on this to pick tools — write it like documentation, not marketing. |
| `inputs_schema` | object | JSON Schema for the stdin payload. **Must** set `additionalProperties: false` and mark required fields. The host validates before execution; your code can trust the payload shape. |
| `outputs` | object | Map of artifact filename → `{type: "file"\|"json", description}`. Declare every artifact you write. |
| `execution` | enum | `local` (in-process host), `remote` (queued sandbox worker), or `hybrid`. |
| `cost_class` | enum | `S`, `M`, or `L` — a coarse compute-weight signal for schedulers. |
| `credit_price` | integer > 0 | Credits charged on **success only**. |
| `prompt_pack` | string \| null | Optional. For BYO-brain machines: a prompt template the *calling agent* runs with its own model before or after invoking the machine. The machine itself still never calls an LLM. |
| `runtime` | object | `{"kind": "subprocess", "entrypoint": "run.py"}`. `subprocess` is the only kind in v2. |

## 3. Runtime contract

The host executes `run.py` as a subprocess. The contract:

1. **stdin** — exactly one JSON document: the payload, already validated against `inputs_schema`. Read it once (`json.load(sys.stdin)`).
2. **`$PITSTOP_ARTIFACT_DIR`** — an absolute path to a writable directory that exists before the process starts. Write output artifacts there and **nowhere else**. Artifact filenames should match the `outputs` map.
3. **Exit codes** — `0` means success: the host settles the credit hold and exposes the artifacts. Any non-zero exit means failure: the host refunds the hold and discards partial artifacts.
4. **Timeout** — the host enforces a global **120 second** wall-clock limit. A timeout is a failure (refund).
5. **stderr** — on any failure path, print one clear, actionable message to stderr. It is surfaced to the calling agent as the error. stdout is ignored.
6. **Determinism** — same payload, same artifacts (network connectors excepted). No hidden state; the process is disposable and must not assume it runs twice.

## 4. Sandbox baseline

Production hosts run `remote` machines in a container with this baseline; write your machine as if all of it is enforced:

- Non-root user (uid 1000), no capability grants.
- **No network** (`--network=none`) by default. Machines that need egress (connectors) must declare it and are granted destination-scoped egress explicitly — see [`docs/connectors.md`](docs/connectors.md).
- Read-only machine directory; the only writable path is `$PITSTOP_ARTIFACT_DIR`.
- Minimal image (see [`docker/machine.Dockerfile`](docker/machine.Dockerfile)); declare any dependency beyond the Python standard library in your PR so the host image can include it.

The local dev runner approximates this (subprocess, fresh temp artifact dir, timeout) and can optionally run the container for full fidelity.

## 5. Secrets

- Never hard-code credentials, tokens, or API keys in `manifest.json`, `run.py`, or `example.json`.
- Convention: `PITSTOP_<MACHINE_ID>_API_KEY` (id upper-cased, hyphens removed or replaced — e.g. `fx-rates` → `PITSTOP_FXRATES_API_KEY`). Base-URL overrides for testing follow the same pattern (`PITSTOP_FXRATES_BASE_URL`).
- If the env var is present, forward it (typically `Authorization: Bearer`); if absent, proceed unauthenticated when the upstream allows it.
- The host injects secrets into the subprocess environment for entitled machines; the machine never persists them to artifacts.

## 6. Metering semantics

The host wraps every run in a credit lifecycle the machine never sees:

```
hold(credit_price) → run → exit 0 → settle
                          → non-zero / timeout → refund
```

The transition to a terminal state is one-way; a machine cannot be charged twice for one job, and a failed run is never charged. Do not implement pricing, retries, or billing logic inside a machine.

## 7. Versioning and compatibility

- Bump `version` PATCH for fixes with identical I/O, MINOR for backward-compatible input additions (new optional fields), MAJOR for anything that breaks an existing payload.
- Never repurpose an `id`. A breaking rewrite that changes the machine's purpose is a new machine.
- Hosts may pin machines by `id@version`.
