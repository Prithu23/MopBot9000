"""Small API over the graph, used by the Streamlit app and the demo script."""

import json
from datetime import datetime

from langgraph.types import Command

from mopbot.graph import STORAGE_DIR, get_graph, new_ticket_id

INDEX = STORAGE_DIR / "tickets.json"


def _config(tid: str) -> dict:
    return {"configurable": {"thread_id": tid}}


def _load_index() -> dict:
    return json.loads(INDEX.read_text()) if INDEX.exists() else {}


def _save(tid: str, state: dict) -> None:
    idx = _load_index()
    idx[tid] = {"ticket_id": tid, "status": state.get("status"),
                "message": state.get("customer_message", "")[:120],
                "updated": datetime.now().isoformat(timespec="seconds")}
    INDEX.parent.mkdir(parents=True, exist_ok=True)
    INDEX.write_text(json.dumps(idx, indent=2))


def ask(message: str, inject_fault: bool = False, today: str | None = None) -> dict:
    """Run a new ticket through the graph. Stops at human_review if it escalates."""
    tid = new_ticket_id()
    state = {"ticket_id": tid, "customer_message": message, "inject_fault": inject_fault, "trace": []}
    if today:
        state["today"] = today
    get_graph().invoke(state, _config(tid))
    result = get_state(tid)
    _save(tid, result)
    return result


def get_state(tid: str) -> dict:
    return dict(get_graph().get_state(_config(tid)).values)


def tickets(status: str | None = None) -> list[dict]:
    rows = sorted(_load_index().values(), key=lambda r: r["updated"], reverse=True)
    return [r for r in rows if status is None or r["status"] == status]


def resolve(tid: str, resolution: str, reviewer: str = "Support specialist") -> dict:
    """Resume an escalated ticket with the human's decision."""
    get_graph().invoke(Command(resume={"resolution": resolution, "reviewer": reviewer}), _config(tid))
    result = get_state(tid)
    _save(tid, result)
    return result
