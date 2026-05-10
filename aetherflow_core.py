import datetime
import json
import os
import uuid
from typing import Any, Dict, List, Optional, Tuple

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
AGENTS_FILE = os.path.join(BASE_DIR, "aetherflow_agents.json")
TRANSACTIONS_LOG = os.path.join(BASE_DIR, "aetherflow_transactions.log")
POLICIES_DIR = os.path.join(BASE_DIR, "policies")

os.makedirs(POLICIES_DIR, exist_ok=True)


def _utc_now() -> str:
    return datetime.datetime.utcnow().replace(microsecond=0).isoformat() + "Z"


def _load_json_file(path: str, default: Any) -> Any:
    try:
        with open(path, "r", encoding="utf-8") as handle:
            return json.load(handle)
    except (FileNotFoundError, json.JSONDecodeError):
        return default


def _save_json_file(path: str, payload: Any) -> None:
    with open(path, "w", encoding="utf-8") as handle:
        json.dump(payload, handle, indent=2)


def _append_log(record: Dict[str, Any]) -> None:
    with open(TRANSACTIONS_LOG, "a", encoding="utf-8") as handle:
        handle.write(json.dumps(record) + "\n")


def _log_transaction(
    agent_id: str,
    event_type: str,
    amount: int,
    new_balance: int,
    description: str = "",
    extra: Optional[Dict[str, Any]] = None,
) -> None:
    record = {
        "timestamp": _utc_now(),
        "agent_id": agent_id,
        "type": event_type,
        "amount": amount,
        "new_balance": new_balance,
        "description": description,
    }
    if extra:
        record.update(extra)
    _append_log(record)


def _load_agents() -> Dict[str, Dict[str, Any]]:
    return _load_json_file(AGENTS_FILE, {})


def _save_agents(agents: Dict[str, Dict[str, Any]]) -> None:
    _save_json_file(AGENTS_FILE, agents)


def _load_transactions(limit: Optional[int] = None) -> List[Dict[str, Any]]:
    if not os.path.exists(TRANSACTIONS_LOG):
        return []

    rows: List[Dict[str, Any]] = []
    with open(TRANSACTIONS_LOG, "r", encoding="utf-8") as handle:
        for line in handle:
            line = line.strip()
            if not line:
                continue
            try:
                rows.append(json.loads(line))
            except json.JSONDecodeError:
                continue

    return rows[-limit:] if limit is not None else rows


def _policy_path(policy_id: str) -> str:
    return os.path.join(POLICIES_DIR, f"{policy_id}.json")


def _default_limits() -> Dict[str, Optional[int]]:
    return {
        "daily_cap_credits": None,
        "monthly_cap_credits": None,
        "per_transaction_cap": None,
    }


def _default_auto_topup() -> Dict[str, Any]:
    return {
        "enabled": False,
        "threshold_credits": None,
        "topup_amount": None,
    }


def normalize_policy(payload: Dict[str, Any]) -> Dict[str, Any]:
    now = _utc_now()
    limits = _default_limits()
    limits.update(payload.get("limits", {}))

    auto_topup = _default_auto_topup()
    auto_topup.update(payload.get("auto_topup", {}))

    return {
        "policy_id": payload.get("policy_id") or f"pol-{uuid.uuid4().hex[:12]}",
        "customer_id": payload.get("customer_id"),
        "mode": payload.get("mode", "manual"),
        "enabled": payload.get("enabled", True),
        "limits": limits,
        "cost_map": payload.get("cost_map", {}),
        "approval_required": payload.get("approval_required", payload.get("mode", "manual") == "manual"),
        "approvers": payload.get("approvers", []),
        "notification_channels": payload.get("notification_channels", []),
        "audit_enabled": payload.get("audit_enabled", True),
        "auto_topup": auto_topup,
        "created_at": payload.get("created_at", now),
        "updated_at": now,
    }


def validate_policy_payload(policy: Dict[str, Any]) -> Tuple[bool, str]:
    required = ["policy_id", "customer_id", "mode", "limits", "cost_map"]
    for field in required:
        if field not in policy or policy[field] in (None, ""):
            return False, f"missing_required_field:{field}"

    if policy["mode"] not in {"manual", "auto"}:
        return False, "invalid_mode"

    if not isinstance(policy.get("enabled"), bool):
        return False, "enabled_must_be_boolean"

    limits = policy.get("limits", {})
    for key in ["daily_cap_credits", "monthly_cap_credits", "per_transaction_cap"]:
        value = limits.get(key)
        if value is not None and (not isinstance(value, int) or value < 0):
            return False, f"invalid_limit:{key}"

    cost_map = policy.get("cost_map", {})
    if not isinstance(cost_map, dict):
        return False, "cost_map_must_be_object"
    for action_name, cost in cost_map.items():
        if not isinstance(action_name, str) or not action_name.strip():
            return False, "invalid_cost_map_key"
        if not isinstance(cost, int) or cost < 0:
            return False, f"invalid_cost_map_value:{action_name}"

    if not isinstance(policy.get("approval_required"), bool):
        return False, "approval_required_must_be_boolean"

    approvers = policy.get("approvers", [])
    if not isinstance(approvers, list):
        return False, "approvers_must_be_list"
    if policy.get("approval_required") and not approvers:
        return False, "approvers_required"

    auto_topup = policy.get("auto_topup", {})
    if not isinstance(auto_topup.get("enabled"), bool):
        return False, "auto_topup_enabled_must_be_boolean"
    for key in ["threshold_credits", "topup_amount"]:
        value = auto_topup.get(key)
        if value is not None and (not isinstance(value, int) or value < 0):
            return False, f"invalid_auto_topup:{key}"
    if auto_topup.get("enabled"):
        if policy.get("mode") != "auto":
            return False, "auto_topup_requires_auto_mode"
        if auto_topup.get("threshold_credits") is None or auto_topup.get("topup_amount") is None:
            return False, "auto_topup_threshold_and_amount_required"

    return True, "ok"


def save_policy(policy: Dict[str, Any]) -> Dict[str, Any]:
    normalized = normalize_policy(policy)
    is_valid, message = validate_policy_payload(normalized)
    if not is_valid:
        return {"ok": False, "error": message}

    _save_json_file(_policy_path(normalized["policy_id"]), normalized)
    _log_transaction(
        "policy",
        "policy_saved",
        0,
        0,
        f"policy={normalized['policy_id']}",
        {"policy_id": normalized["policy_id"], "customer_id": normalized["customer_id"]},
    )
    return {"ok": True, "policy": normalized}


def get_policy(policy_id: str) -> Optional[Dict[str, Any]]:
    return _load_json_file(_policy_path(policy_id), None)


def list_policies() -> List[Dict[str, Any]]:
    items: List[Dict[str, Any]] = []
    for filename in os.listdir(POLICIES_DIR):
        if filename.endswith(".json"):
            policy = _load_json_file(os.path.join(POLICIES_DIR, filename), None)
            if policy:
                items.append(policy)
    return sorted(items, key=lambda item: item.get("updated_at", ""), reverse=True)


def update_policy(policy_id: str, patch: Dict[str, Any]) -> Dict[str, Any]:
    current = get_policy(policy_id)
    if not current:
        return {"ok": False, "error": "policy_not_found"}

    merged = dict(current)
    for key, value in patch.items():
        if isinstance(value, dict) and isinstance(merged.get(key), dict):
            nested = dict(merged[key])
            nested.update(value)
            merged[key] = nested
        else:
            merged[key] = value

    merged["policy_id"] = policy_id
    return save_policy(merged)


def register_agent(agent_id: str, initial_credits: int = 1000) -> Dict[str, Any]:
    agents = _load_agents()
    if agent_id in agents:
        return {"ok": False, "error": "agent_exists"}

    api_key = uuid.uuid4().hex
    agents[agent_id] = {
        "credits": int(initial_credits),
        "api_key": api_key,
        "created_at": _utc_now(),
        "last_active": None,
    }
    _save_agents(agents)
    _log_transaction(agent_id, "registration", int(initial_credits), int(initial_credits), "agent_registered")
    return {
        "ok": True,
        "agent_id": agent_id,
        "balance": int(initial_credits),
        "api_key": api_key,
    }


def _find_agent_by_key(api_key: str) -> Optional[str]:
    agents = _load_agents()
    for agent_id, record in agents.items():
        if record.get("api_key") == api_key:
            return agent_id
    return None


def authorize_agent(api_key: str) -> Optional[str]:
    if not api_key:
        return None
    return _find_agent_by_key(api_key)


def get_balance(agent_id: str) -> Dict[str, Any]:
    agents = _load_agents()
    if agent_id not in agents:
        return {"ok": False, "error": "agent_not_found"}
    return {"ok": True, "agent_id": agent_id, "balance": agents[agent_id]["credits"]}


def add_credits(agent_id: str, amount: int, description: str = "") -> Dict[str, Any]:
    agents = _load_agents()
    if agent_id not in agents:
        return {"ok": False, "error": "agent_not_found"}

    amount = int(amount)
    agents[agent_id]["credits"] += amount
    agents[agent_id]["last_active"] = _utc_now()
    _save_agents(agents)
    _log_transaction(agent_id, "addition", amount, agents[agent_id]["credits"], description)
    return {"ok": True, "agent_id": agent_id, "balance": agents[agent_id]["credits"]}


def evaluate_policy_guardrails(policy: Dict[str, Any], amount: int, current_balance: int) -> Tuple[bool, List[str]]:
    reasons: List[str] = []
    if not policy.get("enabled", True):
        reasons.append("policy_disabled")

    limits = policy.get("limits", {})
    per_transaction_cap = limits.get("per_transaction_cap")
    if per_transaction_cap is not None and amount > per_transaction_cap:
        reasons.append("per_transaction_cap_exceeded")

    auto_topup = policy.get("auto_topup", {})
    if policy.get("mode") == "manual":
        reasons.append("manual_mode_requires_approval")
    elif auto_topup.get("enabled"):
        threshold = auto_topup.get("threshold_credits")
        if threshold is not None and current_balance - amount < threshold:
            reasons.append("would_trigger_auto_topup")

    return len(reasons) == 0, reasons


def deduct_credits(agent_id: str, amount: int, description: str = "", policy_id: Optional[str] = None) -> Dict[str, Any]:
    agents = _load_agents()
    if agent_id not in agents:
        return {"ok": False, "error": "agent_not_found"}

    amount = int(amount)
    current_balance = agents[agent_id]["credits"]
    if current_balance < amount:
        return {"ok": False, "error": "insufficient_credits", "balance": current_balance}

    guardrail_result = None
    if policy_id:
        policy = get_policy(policy_id)
        if not policy:
            return {"ok": False, "error": "policy_not_found"}
        allowed, reasons = evaluate_policy_guardrails(policy, amount, current_balance)
        guardrail_result = {"allowed": allowed, "reasons": reasons, "policy_id": policy_id}

    agents[agent_id]["credits"] = current_balance - amount
    agents[agent_id]["last_active"] = _utc_now()
    _save_agents(agents)
    _log_transaction(
        agent_id,
        "deduction",
        amount,
        agents[agent_id]["credits"],
        description,
        {"policy_id": policy_id} if policy_id else None,
    )
    return {
        "ok": True,
        "agent_id": agent_id,
        "balance": agents[agent_id]["credits"],
        "guardrails": guardrail_result,
    }


def analytics_summary() -> Dict[str, Any]:
    agents = _load_agents()
    transactions = _load_transactions()
    total_balance = sum(item.get("credits", 0) for item in agents.values())
    total_deductions = sum(item.get("amount", 0) for item in transactions if item.get("type") == "deduction")
    total_additions = sum(item.get("amount", 0) for item in transactions if item.get("type") in {"addition", "registration"})
    return {
        "ok": True,
        "agents": len(agents),
        "total_balance": total_balance,
        "transactions": len(transactions),
        "total_deductions": total_deductions,
        "total_additions": total_additions,
        "recent_transactions": transactions[-10:],
    }


def analytics_agents() -> Dict[str, Any]:
    agents = _load_agents()
    items = []
    for agent_id, record in agents.items():
        items.append(
            {
                "agent_id": agent_id,
                "balance": record.get("credits", 0),
                "created_at": record.get("created_at"),
                "last_active": record.get("last_active"),
            }
        )
    return {"ok": True, "agents": items}
