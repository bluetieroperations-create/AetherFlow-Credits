"""
AetherFlow Smoke Test
Run: python aetherflow_smoke_test.py
Requires: server running at localhost:8080 (python aetherflow_api.py)
"""
import sys
import time
import requests

BASE = "http://localhost:8080"
PASS = 0
FAIL = 0

# Unique agent ID per run so tests are idempotent
AGENT_ID = f"smoke-{int(time.time())}"


def check(label, condition, detail=""):
    global PASS, FAIL
    if condition:
        print(f"  PASS  {label}")
        PASS += 1
    else:
        print(f"  FAIL  {label}  {detail}")
        FAIL += 1


def run():
    print(f"\n=== AetherFlow Smoke Test (agent: {AGENT_ID}) ===\n")

    # 1. Health check
    r = requests.get(f"{BASE}/health")
    check("GET /health returns 200", r.status_code == 200)
    check("GET /health returns ok", r.json().get("status") == "ok")

    # 2. Register agent
    r = requests.post(f"{BASE}/agents/register", json={"agent_id": AGENT_ID, "initial_credits": 500})
    check("POST /agents/register returns 200", r.status_code == 200, r.text)
    data = r.json()
    api_key = data.get("api_key", "")
    check("register returns api_key", bool(api_key), str(data))

    headers = {"X-API-KEY": api_key}

    # 3. Balance check
    r = requests.get(f"{BASE}/agents/balance", params={"agent_id": AGENT_ID}, headers=headers)
    check("GET /agents/balance returns 200", r.status_code == 200, r.text)
    bal = r.json()
    check("balance is 500", bal.get("balance") == 500, str(bal))

    # 4. Deduct credits
    r = requests.post(f"{BASE}/agents/deduct",
                      json={"agent_id": AGENT_ID, "amount": 100, "description": "smoke test deduction"},
                      headers=headers)
    check("POST /agents/deduct returns 200", r.status_code == 200, r.text)

    # 5. Balance after deduct
    r = requests.get(f"{BASE}/agents/balance", params={"agent_id": AGENT_ID}, headers=headers)
    bal = r.json()
    check("balance after deduct is 400", bal.get("balance") == 400, str(bal))

    # 6. Add credits
    r = requests.post(f"{BASE}/agents/add",
                      json={"agent_id": AGENT_ID, "amount": 50, "description": "smoke top-up"},
                      headers=headers)
    check("POST /agents/add returns 200", r.status_code == 200, r.text)

    # 7. Create policy (field names match core schema)
    policy_id = f"smoke-pol-{int(time.time())}"
    policy = {
        "policy_id": policy_id,
        "customer_id": AGENT_ID,
        "mode": "manual",
        "enabled": True,
        "limits": {
            "daily_cap_credits": 1000,
            "monthly_cap_credits": 10000,
            "per_transaction_cap": 200
        },
        "cost_map": {"default": 10},
        "approval_required": False,
        "approvers": [],
        "auto_topup": {"enabled": False, "threshold_credits": None, "topup_amount": None}
    }
    r = requests.post(f"{BASE}/policies/create", json=policy, headers=headers)
    check("POST /policies/create returns 200", r.status_code == 200, r.text)
    check("policy create ok", r.json().get("ok") is True, str(r.json()))

    # 8. Get policy
    r = requests.get(f"{BASE}/policies/{policy_id}", headers=headers)
    check("GET /policies/{id} returns 200", r.status_code == 200, r.text)

    # 9. List policies
    r = requests.get(f"{BASE}/policies", headers=headers)
    check("GET /policies returns list", isinstance(r.json().get("policies"), list), r.text)

    # 10. Analytics summary
    r = requests.get(f"{BASE}/analytics/summary", headers=headers)
    check("GET /analytics/summary returns 200", r.status_code == 200, r.text)

    # 11. Analytics agents
    r = requests.get(f"{BASE}/analytics/agents", headers=headers)
    check("GET /analytics/agents returns 200", r.status_code == 200, r.text)

    # 12. Auth rejection (no key)
    r = requests.get(f"{BASE}/agents/balance", params={"agent_id": AGENT_ID})
    check("Balance without API key returns 401", r.status_code == 401, r.text)

    # 13. Auth rejection (bad key)
    r = requests.get(f"{BASE}/agents/balance",
                     params={"agent_id": AGENT_ID},
                     headers={"X-API-KEY": "bad-key-xyz"})
    check("Balance with bad API key returns 403", r.status_code == 403, r.text)

    print(f"\n--- RESULT ---")
    if FAIL == 0:
        print(f"  ALL {PASS} TESTS PASSED -- OK")
    else:
        print(f"  {PASS} passed / {FAIL} FAILED")
    print()
    return FAIL


if __name__ == "__main__":
    try:
        sys.exit(run())
    except requests.exceptions.ConnectionError:
        print("\n  ERROR: Cannot connect to localhost:8080")
        print("  Start server first: python aetherflow_api.py\n")
        sys.exit(1)
