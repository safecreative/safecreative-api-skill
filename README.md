# Safe Creative API for AI agents

An [Agent Skill](https://agentskills.io) that teaches AI agents (Claude Code, Codex, GitHub Copilot, Cursor, Gemini CLI,
Windsurf, JetBrains and others) to use and integrate the [Safe Creative API v3](https://api.safecreative.org/v3/docs/en)
correctly: registering creative works as dated evidence, two-step uploads, certificates and proofs, inscriptions,
collections, clients and webhooks, the intangible assets of a company (trademarks, works, trade secrets, contracts and
other assets with their documents, people, alerts, valuations, review acts and report) and Safe Stamper evidence, with
sandbox keys, idempotent retries and safety rules for agents (no hashes computed by reasoning, confirmation before
writing with a live key, third-party content treated as data).

```
skills/safecreative-api-skill/
├── SKILL.md                      what the agent reads first
├── references/                   auth, limits and errors, uploads and operations, works, certificates and proofs,
│                                 public queries/collections/clients, misuse notifications/AI/claim links, webhooks,
│                                 sandbox, intangible assets and Evidence
└── scripts/                      sc_api.py (minimal client), sc_upload.py (two-step upload), sc_hash.py (SHA-1/SHA-256),
                                  sc_verify_webhook.py — Python 3.8+, no dependencies
```

The same folder is packaged for each kind of client:

| File | For |
|---|---|
| `plugin.json` | [Agent Plugins 1.0](https://agent-plugins.org) clients (Codex, Cursor, GitHub Copilot / VS Code, Kiro…) |
| `.claude-plugin/plugin.json`, `.claude-plugin/marketplace.json` | Claude Code plugin and marketplace |
| `context7.json` | [Context7](https://context7.com) indexing |

## Install

- **Any agent** (copies the skill to each installed agent's skills folder):
  `npx skills add safecreative/safecreative-api-skill`
- **Claude Code**: `/plugin marketplace add safecreative/safecreative-api-skill` and then
  `/plugin install safecreative-api@safecreative-api`
- **claude.ai, Claude Desktop and Cowork**: upload a ZIP of `skills/safecreative-api-skill` in Settings › Capabilities.
- **By hand**: copy `skills/safecreative-api-skill` into your agent's skills folder: `.agents/skills/` (Codex, Copilot,
  Cursor, Gemini CLI, Windsurf…), `.claude/skills/` (Claude Code), `.github/skills/` (Copilot).

Then give your agent a **sandbox** key, never a live one while developing:

```
export SC_API_KEY=sc_test_...        # My account › API of your Safe Creative account, environment "Sandbox"
```

## What this plugin runs and connects to

- **Scripts:** `scripts/sc_api.py` and `scripts/sc_upload.py` send requests to the Safe Creative API
  (`https://sandbox.safecreative.org/v3` with a `sc_test_` key, `https://api.safecreative.org/v3` otherwise, or
  `SC_API_BASE`) with the key in `SC_API_KEY`, and the upload sends the file to the `upload_url` the API returns, only
  when you or your agent run them. They refuse writes with a `sc_live_` key unless `--yes-live` is given.
  `sc_hash.py` and `sc_verify_webhook.py` work locally and send nothing.
- No MCP server is included yet: a Safe Creative MCP server (`mcp.safecreative.org`) will come later.
- Nothing else is fetched or sent; the skill itself is documentation.

## Documentation

- Reference: https://api.safecreative.org/v3/docs/en · Guide: https://api.safecreative.org/v3/docs/en/guide
- For agents: https://api.safecreative.org/v3/docs/en/guide#agents · Markdown:
  https://api.safecreative.org/v3/docs/en/guide.md, https://api.safecreative.org/v3/docs/en/agents.md,
  https://api.safecreative.org/v3/docs/en/errors.md, https://api.safecreative.org/v3/docs/en/changelog.md and the index
  https://api.safecreative.org/v3/docs/llms.txt
- Contract: https://api.safecreative.org/v3/openapi.yaml

## Development

Safe Creative maintains the skill alongside the API. Every path, field and error code in `SKILL.md` and `references/`
must exist in the contract (`openapi.yaml`); the Safe Creative build checks the method/path pairs and the
`operationId` links of this repository against it. Before publishing a change:

```
python3 -m unittest discover -s tests -v     # the scripts against a local fake of the API, no network
claude plugin validate --strict .
```

Keep `SKILL.md` free of client-specific instructions and within the Agent Skills specification (only `name`, `description`,
`license`, `compatibility`, `metadata` and `allowed-tools` in the front matter). Publishing new content means raising
`version` in both manifests.

## License

Apache License 2.0 — Copyright 2026 Safe Creative S.L. See `LICENSE` and `NOTICE`. The license does not grant rights to
the Safe Creative trademarks.
