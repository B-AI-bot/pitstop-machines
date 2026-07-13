# Agent discovery: catalog.json and llms.txt

Machines are only useful if agents can find them without a human pasting documentation into a prompt. Hosts that serve machines should expose two **unauthenticated** discovery surfaces at their API root:

## `GET /catalog.json`

The machine catalog as plain JSON, generated from the manifests. Fields are filtered to what a caller needs — identity, contract, price — never internal state:

```json
{
  "machines": [
    {
      "id": "invoice-docx",
      "version": "1.0.0",
      "title": "Invoice DOCX",
      "intro": "Render a professional DOCX invoice with computed line totals.",
      "inputs_schema": { "...": "..." },
      "outputs": {
        "invoice.docx": {"type": "file", "description": "Rendered DOCX invoice."}
      },
      "credit_price": 5
    }
  ]
}
```

An agent can fetch this, pick a machine, build a payload that validates against `inputs_schema`, and call the host's run endpoint or MCP tool — no onboarding conversation required.

## `GET /llms.txt`

The [llms.txt convention](https://llmstxt.org): a Markdown index written for language models. Keep it short — what the service is, how auth works, a one-line-per-machine list linking to `catalog.json`, and the exact tool names an MCP client will see:

```markdown
# Pitstop

Metered execution of deterministic machines over MCP. Agents pay credits
per successful run; failures are auto-refunded.

## Machines

Full contracts: /catalog.json

- invoice-docx: render a DOCX invoice from structured line items (5 credits)
- fx-rates: latest ECB exchange rates for a base currency (1 credit)

## MCP tools

pitstop_catalog, pitstop_run, pitstop_status, pitstop_result
```

## Why unauthenticated

Discovery is marketing to agents. If `catalog.json` sits behind a login, no crawler, no LLM with web access, and no autonomous agent will ever route a task to your machines. Authentication belongs on **execution** (running a machine, reading results), never on the catalog.

Rules of thumb:

- Generate both files from the manifests at startup — never hand-maintain them.
- Filter aggressively: no internal IDs, no infrastructure hostnames, no user data.
- Serve them at the API root with long-ish cache headers; they change only on deploy.
