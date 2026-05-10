# AetherFlow Credits — Full Handoff Document
**Date:** 2026-05-10
**Status:** Live in Production
**Owner:** BlueTier Operations (bluetier.operations@gmail.com)

---

## What Is AetherFlow Credits?

AetherFlow Credits is a **pay-as-you-go credit metering SaaS** for AI agents and automation pipelines.

Developers register an agent, receive credits and an API key, then spend credits on actions. Operators control spending with policies, set limits, and view analytics. The model is designed to feel like token usage — simple, recurring, metered, and easy to monetize.

**The problem it solves:** AI builders have no lightweight, hosted way to meter agent actions, cap spending, and charge customers by usage. AetherFlow fills that gap.

---

## Live Production Details

| Item | Value |
|---|---|
| **Live URL** | `https://web-production-fb38bb.up.railway.app` |
| **Health check** | `GET /health` → `{"status":"ok","service":"aetherflow-credits"}` |
| **Hosting** | Railway (free trial — 30 days / $5.00 credit remaining) |
| **GitHub Repo** | `github.com/bluetieroperations-create/AetherFlow-Credits` |
| **Stack** | Python 3.12 + Flask + Gunicorn |
| **Storage** | Disk-backed JSON (MVP) — upgrade to Postgres after traction |
| **Deploy trigger** | Push to `main` → Railway auto-deploys |

---

## Architecture

```
Client
  │
  ▼
Flask API (aetherflow_api.py)
  │
  ├── Auth layer (_require_auth) — X-API-KEY header
  │
  ├── aetherflow_core.py
  │     ├── Agent wallet (credits, api_key, timestamps)
  │     ├── Policy engine (limits, cost_map, guardrails)
  │     ├── Transaction log (append-only JSONL)
  │     └── Analytics aggregation
  │
  ├── aetherflow_agents.json  ← agent store (sensitive — not in git)
  ├── aetherflow_transactions.log  ← audit trail (not in git)
  └── policies/  ← JSON policy files per customer
```

---

## API Reference

### Public Endpoints (no auth required)

#### `GET /health`
```
Response: {"status": "ok", "service": "aetherflow-credits"}
```

#### `POST /agents/register`
Register a new agent. Returns API key — store it, it's shown only once.
```json
Request:  { "agent_id": "my-agent", "initial_credits": 1000 }
Response: { "ok": true, "agent_id": "my-agent", "balance": 1000, "api_key": "abc123..." }
```

---

### Protected Endpoints (require `X-API-KEY` header)

All protected routes return `401` if no key, `403` if invalid key.

#### `GET /agents/balance?agent_id=my-agent`
```json
Response: { "ok": true, "agent_id": "my-agent", "balance": 950 }
```

#### `POST /agents/deduct`
```json
Request:  { "agent_id": "my-agent", "amount": 50, "description": "api call", "policy_id": "pol-abc" }
Response: { "message": {...}, "balance": {...} }
```

#### `POST /agents/add`
```json
Request:  { "agent_id": "my-agent", "amount": 500, "description": "top-up purchase" }
Response: { "message": "...", "balance": {...} }
```

#### `POST /policies/create`
```json
Request: {
  "policy_id": "starter-policy",
  "customer_id": "my-agent",
  "mode": "manual",
  "enabled": true,
  "limits": {
    "daily_cap_credits": 1000,
    "monthly_cap_credits": 10000,
    "per_transaction_cap": 200
  },
  "cost_map": { "default": 10, "heavy_task": 50 },
  "approval_required": false,
  "approvers": [],
  "auto_topup": { "enabled": false, "threshold_credits": null, "topup_amount": null }
}
Response: { "ok": true, "policy": {...} }
```

#### `GET /policies/<policy_id>`
#### `GET /policies`
#### `PATCH /policies/<policy_id>`
#### `POST /policies/<policy_id>/enable-auto-topup`
#### `POST /policies/<policy_id>/disable-auto-topup`

#### `GET /analytics/summary`
```json
Response: {
  "ok": true,
  "agents": 1,
  "total_balance": 950,
  "total_additions": 1000,
  "total_deductions": 50,
  "transactions": 2,
  "recent_transactions": [...]
}
```

#### `GET /analytics/agents`
Returns per-agent breakdown.

---

## Data Model

### Agent Record (`aetherflow_agents.json`)
```json
{
  "my-agent": {
    "credits": 950,
    "api_key": "abc123...",
    "created_at": "2026-05-10T05:31:59Z",
    "last_active": "2026-05-10T05:31:59Z"
  }
}
```

### Policy Record (`policies/<policy_id>.json`)
```json
{
  "policy_id": "starter-policy",
  "customer_id": "my-agent",
  "mode": "manual",
  "enabled": true,
  "limits": {
    "daily_cap_credits": 1000,
    "monthly_cap_credits": 10000,
    "per_transaction_cap": 200
  },
  "cost_map": { "default": 10 },
  "approval_required": false,
  "approvers": [],
  "auto_topup": { "enabled": false },
  "audit_enabled": true,
  "created_at": "2026-05-10T05:31:59Z",
  "updated_at": "2026-05-10T05:31:59Z"
}
```

### Transaction Log Entry (`aetherflow_transactions.log`)
```json
{"timestamp":"2026-05-10T05:31:59Z","agent_id":"my-agent","type":"deduction","amount":50,"new_balance":950,"description":"api call"}
```

---

## Quick Start (Run Locally)

```bash
# Clone
git clone https://github.com/bluetieroperations-create/AetherFlow-Credits.git
cd AetherFlow-Credits

# Install
pip install -r requirements.txt

# Run
python aetherflow_api.py
# Server starts at http://localhost:8080

# Smoke test (in a second terminal)
python aetherflow_smoke_test.py
# Expected: ALL 17 TESTS PASSED
```

---

## Deployment (Railway)

- **Repo:** `bluetieroperations-create/AetherFlow-Credits`
- **Deploy:** Push to `main` — Railway auto-deploys via `railway.toml`
- **Start command:** `gunicorn aetherflow_api:app --bind 0.0.0.0:$PORT --workers 2 --timeout 60`
- **Health check:** `GET /health`
- **Env vars needed:** None for MVP (disk storage, no external services)

To redeploy manually: push any commit to `main`.

---

## Security Notes

| Item | Status |
|---|---|
| API key auth on all protected routes | Enforced |
| `aetherflow_agents.json` (contains keys) | In `.gitignore` — never pushed |
| `aetherflow_transactions.log` | In `.gitignore` — never pushed |
| Auto top-up | Off by default — requires explicit policy flag |
| Financial transactions | Manual approval default — no autonomous spend |
| HTTPS | Enforced by Railway |

**Important:** `aetherflow_agents.json` lives on Railway's disk. If the service restarts or is redeployed, this file may reset. Before going to production scale, migrate to a persistent database (Railway Postgres plugin — one click, ~$5/mo).

---

## Monetization Model

| Tier | Price | Credits | Target |
|---|---|---|---|
| **Trial** | Free | 1,000 | Developer onboarding |
| **Starter** | $9/mo | 10,000 | Solo builders |
| **Pro** | $29/mo | 50,000 | Small teams |
| **Scale** | $99/mo | 250,000 | Agencies / products |

**Top-up packs** (one-time):
- 5,000 credits — $5
- 25,000 credits — $20
- 100,000 credits — $65

Revenue mechanic: customer registers (free trial), burns through credits building their agent, buys a pack or subscribes. Retention via usage analytics, policy controls, and support.

---

## Current Backlog (Prioritized)

### P0 — Do before first paying customer
- [ ] Migrate `aetherflow_agents.json` to Railway Postgres (prevents data loss on redeploy)
- [ ] Add payment integration (Stripe) — trigger `POST /agents/add` on successful charge
- [ ] Rate limiting on `/agents/register` (prevent abuse)

### P1 — First week after launch
- [ ] Landing page with pricing and register CTA
- [ ] Email on registration (welcome + API key reminder)
- [ ] Customer dashboard (balance, usage chart, policy editor)
- [ ] Implement `is_auto_topup_allowed` guardrail in deduction flow

### P2 — Growth
- [ ] Webhook on low balance (alert customer before they run out)
- [ ] Usage export (CSV download for enterprise)
- [ ] Multi-agent support per customer account
- [ ] SDKs (Python, Node)

---

## File Map

```
AetherFlow-Credits/
├── aetherflow_api.py        # Flask REST API — 13 endpoints
├── aetherflow_core.py       # Credit engine — agents, balances, policies, analytics
├── aetherflow_smoke_test.py # 17-point integration test suite
├── requirements.txt         # flask, gunicorn
├── Procfile                 # Railway/Heroku process definition
├── railway.toml             # Railway deploy config
├── .gitignore               # Excludes agents.json, transactions.log, secrets
└── policies/                # JSON policy files (one per customer)
```

---

## Key Contacts

| Role | Contact |
|---|---|
| Owner / Operator | bluetier.operations@gmail.com |
| GitHub Org | bluetieroperations-create |
| Railway Account | bluetier.operations@gmail.com |

---

## Known Limitations (MVP)

1. **Disk storage** — data lives on Railway's ephemeral disk. Redeploys may wipe agent records. Fix: add Railway Postgres before first real customer.
2. **No payment processor** — top-ups must be done manually via `POST /agents/add`. Fix: wire Stripe webhooks to the add endpoint.
3. **Single server** — one gunicorn instance, 2 workers. Fine for MVP, scale horizontally after traction.
4. **No rate limiting** — `/agents/register` is open. Add `flask-limiter` before public launch.
5. **Auto top-up not enforced** — policy field exists, guardrail logic is scaffolded but not wired into the deduction flow.

---

*Built by OpenClaw AI Orchestrator — BlueTier Operations*
*Smoke tested: 17/17 passing | Production verified: 2026-05-10*
