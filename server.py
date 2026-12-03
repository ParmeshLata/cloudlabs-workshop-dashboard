"""CloudLabs workshop operations dashboard API and static file server."""

from __future__ import annotations

import json
import random
import re
import threading
import time
from datetime import datetime, timezone
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse


ROOT = Path(__file__).resolve().parent
HOST = "127.0.0.1"
PORT = 8000
HOURLY_RATES = {"Standard_D2s_v5": 0.096, "Standard_D4s_v5": 0.192, "Standard_B2s": 0.042}
STEPS = ["Connect to lab", "Explore Azure portal", "Deploy resources", "Configure networking", "Validate deployment", "Clean up"]
STATES = ["provisioning", "ready", "in_use", "failed", "deprovisioned"]
LOCK = threading.RLock()
RNG = random.Random(19)
ENVIRONMENTS: list[dict] = []
LAST_DRIFT = time.time()


def iso(ts: float) -> str:
    return datetime.fromtimestamp(ts, timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z")


def seed_data() -> None:
    now = time.time()
    regions = ["East US", "West Europe", "Southeast Asia"]
    vm_types = list(HOURLY_RATES)
    for i in range(1, 121):
        state = "in_use" if i % 5 in (0, 1, 2) else "ready"
        if i % 17 == 0:
            state = "failed"
        elif i % 29 == 0:
            state = "provisioning"
        elif i % 31 == 0:
            state = "deprovisioned"
        progress = ((i * 13) % 97) if state == "in_use" else (100 if state == "ready" else 0)
        step = min(len(STEPS) - 1, progress // 20) if state == "in_use" else 0
        started = now - (3600 + (i * 337) % 18000)
        current = now - ((i * 71) % 2400)
        state_started = now - 6 if state == "provisioning" else started
        stuck = i in (12, 26, 67, 97)
        if stuck:
            current = now - 1800 - i
            step = 3 if i != 67 else 4
            progress = 65
        ENVIRONMENTS.append({
            "id": f"LAB-{i:03d}", "learner": f"Learner {i:03d}",
            "email": f"learner{i:03d}@workshop.example", "state": state,
            "progress": progress, "current_step": STEPS[step], "step_index": step + 1,
            "step_started_at": current, "started_at": started, "state_started_at": state_started,
            "stopped_at": now - ((i * 53) % 3600) if state == "deprovisioned" else None,
            "region": regions[i % len(regions)], "vm_size": vm_types[i % len(vm_types)],
            "failure_reason": "Quota exceeded" if state == "failed" and i % 2 else ("Image pull timed out" if state == "failed" else None),
        })


def update_world() -> None:
    """Advance provisioning and learner progress occasionally on the server."""
    global LAST_DRIFT
    now = time.time()
    if now - LAST_DRIFT < 12:
        return
    LAST_DRIFT = now
    for env in ENVIRONMENTS:
        if env["state"] == "provisioning" and now - env["state_started_at"] > 18:
            env["state"] = "ready"
            env["state_started_at"] = now
        elif env["state"] == "in_use" and RNG.random() < 0.018:
            env["progress"] = min(100, env["progress"] + RNG.randint(2, 8))
            env["step_started_at"] = now
            step = min(len(STEPS) - 1, env["progress"] // 20)
            env["current_step"] = STEPS[step]
            env["step_index"] = step + 1
            if env["progress"] >= 100:
                env["state"] = "ready"


def public_environment(env: dict, now: float) -> dict:
    runtime_end = min(now, env["stopped_at"]) if env["stopped_at"] is not None else now
    runtime = max(0, runtime_end - env["started_at"])
    return {
        "id": env["id"], "learner": env["learner"], "email": env["email"], "state": env["state"],
        "progress": env["progress"], "current_step": env["current_step"], "step_index": env["step_index"],
        "step_elapsed_seconds": max(0, int(now - env["step_started_at"])),
        "step_started_at": iso(env["step_started_at"]), "runtime_seconds": int(runtime),
        "region": env["region"], "vm_size": env["vm_size"],
        "estimated_spend": round(runtime / 3600 * HOURLY_RATES[env["vm_size"]], 2),
        "failure_reason": env["failure_reason"],
    }


def get_environments(query: dict) -> dict:
    with LOCK:
        update_world()
        now = time.time()
        rows = [public_environment(e, now) for e in ENVIRONMENTS]
    state = query.get("state", [""])[0]
    search = query.get("q", [""])[0].strip().lower()
    if state in STATES:
        rows = [r for r in rows if r["state"] == state]
    if search:
        rows = [r for r in rows if search in r["id"].lower() or search in r["learner"].lower() or search in r["email"].lower() or search in r["current_step"].lower()]
    sort = query.get("sort", ["id"])[0]
    if sort not in {"id", "state", "progress", "step_elapsed_seconds", "estimated_spend", "learner"}:
        sort = "id"
    direction = query.get("order", ["asc"])[0]
    if sort == "state":
        priority = {"failed": 0, "in_use": 1, "provisioning": 2, "ready": 3, "deprovisioned": 4}
        rows.sort(key=lambda r: (priority[r["state"]], -r["step_elapsed_seconds"] if r["state"] == "in_use" else 0), reverse=direction == "desc")
    else:
        rows.sort(key=lambda r: r[sort], reverse=direction == "desc")
    # Session totals are calculated against the full seeded set, independent of table filters.
    all_rows = [public_environment(e, now) for e in ENVIRONMENTS]
    summary = {
        "total": len(all_rows), "active": sum(r["state"] in ("ready", "in_use", "provisioning") for r in all_rows),
        "in_use": sum(r["state"] == "in_use" for r in all_rows),
        "failures": sum(r["state"] == "failed" for r in all_rows),
        "estimated_spend": round(sum(r["estimated_spend"] for r in all_rows), 2),
        "average_completion": round(sum(r["progress"] for r in all_rows) / len(all_rows)),
        "states": {s: sum(r["state"] == s for r in all_rows) for s in STATES},
    }
    return {"environments": rows, "summary": summary, "updated_at": iso(now), "count": len(rows)}


def get_at_risk_candidates() -> list[dict]:
    """Use observable session fields to choose who the optional summary should review."""
    with LOCK:
        update_world()
        now = time.time()
        rows = [public_environment(e, now) for e in ENVIRONMENTS]
    candidates = []
    for row in rows:
        failed = row["state"] == "failed"
        stalled = row["state"] == "in_use" and row["step_elapsed_seconds"] >= 20 * 60
        if failed or stalled:
            # Do not send email addresses or other contact details to the model.
            candidates.append({
                "id": row["id"], "learner": row["learner"], "state": row["state"],
                "current_step": row["current_step"], "progress": row["progress"],
                "step_elapsed_seconds": row["step_elapsed_seconds"],
                "failure_reason": row["failure_reason"],
            })
    return candidates


def rule_based_at_risk(candidates: list[dict]) -> dict:
    alerts = []
    for row in candidates:
        failed = row["state"] == "failed"
        minutes = row["step_elapsed_seconds"] // 60
        alerts.append({
            "id": row["id"], "learner": row["learner"], "state": row["state"],
            "current_step": row["current_step"], "severity": "high" if failed or minutes >= 40 else "medium",
            "reason": (row["failure_reason"] or "Environment failed") if failed else f"On this step for {minutes} minutes",
            "suggested_action": "Review the environment logs and reprovision if appropriate" if failed else "Check in with the learner and review the current step",
            "step_elapsed_seconds": row["step_elapsed_seconds"],
        })
    failed_count = sum(alert["state"] == "failed" for alert in alerts)
    stalled_count = sum(alert["state"] == "in_use" for alert in alerts)
    if not alerts:
        summary = "No learners currently meet the at-risk rules."
    else:
        signals = []
        if failed_count:
            signals.append(f"{failed_count} failed")
        if stalled_count:
            signals.append(f"{stalled_count} on a step for 20+ minutes")
        summary = f"{len(alerts)} learners flagged: " + "; ".join(signals) + "."
    return {"mode": "rules", "summary": summary, "alerts": alerts}


def generate_at_risk_summary() -> dict:
    candidates = get_at_risk_candidates()
    fallback = rule_based_at_risk(candidates)
    if not candidates:
        return fallback
    try:
        from ai.at_risk import summarize_candidates

        model_result = summarize_candidates(candidates)
        candidate_by_id = {row["id"]: row for row in candidates}
        model_by_id = {
            alert["id"]: alert for alert in model_result.get("alerts", [])
            if isinstance(alert, dict) and alert.get("id") in candidate_by_id
        }
        alerts = []
        for base in fallback["alerts"]:
            suggested = model_by_id.get(base["id"], {})
            severity = suggested.get("severity", base["severity"])
            if base["severity"] == "high":
                severity = "high"
            alerts.append({
                **base,
                "severity": severity if severity in ("medium", "high") else base["severity"],
                "reason": str(suggested.get("reason") or base["reason"])[:240],
            })
        return {"mode": "ai", "summary": fallback["summary"], "alerts": alerts}
    except Exception:
        fallback["notice"] = "Local AI is unavailable. Showing rule-based flags."
        return fallback


class Handler(SimpleHTTPRequestHandler):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, directory=str(ROOT / "static"), **kwargs)

    def log_message(self, fmt, *args):
        print(f"[{self.log_date_time_string()}] {fmt % args}")

    def send_json(self, payload: dict, status: int = 200) -> None:
        body = json.dumps(payload).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        parsed = urlparse(self.path)
        if parsed.path == "/api/environments":
            try:
                self.send_json(get_environments(parse_qs(parsed.query)))
            except Exception as exc:
                self.send_json({"error": "Could not load workshop data", "detail": str(exc)}, 500)
            return
        if parsed.path.startswith("/api/"):
            self.send_json({"error": "Not found"}, 404)
            return
        if parsed.path == "/":
            self.path = "/index.html"
        super().do_GET()

    def do_POST(self):
        if urlparse(self.path).path == "/api/at-risk":
            self.send_json(generate_at_risk_summary())
            return
        match = re.fullmatch(r"/api/environments/(LAB-\d{3})/reprovision", urlparse(self.path).path)
        if not match:
            self.send_json({"error": "Not found"}, 404)
            return
        with LOCK:
            update_world()
            env = next((e for e in ENVIRONMENTS if e["id"] == match.group(1)), None)
            if env is None:
                self.send_json({"error": "Environment not found"}, 404)
                return
            if env["state"] != "failed":
                self.send_json({"error": "Only failed environments can be reprovisioned"}, 409)
                return
            now = time.time()
            env.update(state="provisioning", started_at=now, state_started_at=now, stopped_at=None, step_started_at=now, failure_reason=None, progress=0, current_step=STEPS[0], step_index=1)
        self.send_json({"id": env["id"], "state": env["state"], "message": "Reprovisioning started"}, 202)


if __name__ == "__main__":
    seed_data()
    print(f"CloudLabs dashboard running at http://{HOST}:{PORT}")
    ThreadingHTTPServer((HOST, PORT), Handler).serve_forever()
