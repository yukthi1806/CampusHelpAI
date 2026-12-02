"""Separate-process A2A-style specialist endpoint using JSON-RPC 2.0 envelopes."""
from fastapi import FastAPI
from pydantic import BaseModel
from datetime import datetime, timezone
import uuid

app = FastAPI(title="CampusHelp A2A Policy Specialist", version="1.0.0")

POLICY_KNOWLEDGE = """You are the remote policy specialist. You do not invent policy. Inspect the supplied retrieved passages. Return: specialist_summary, supported_facts, missing_evidence, possible_conflicts. If the passages do not support a claim, say so. If two passages differ, explicitly identify the conflict and request staff review."""

class A2ARequest(BaseModel):
    jsonrpc: str = "2.0"
    method: str = "message/send"
    id: str | None = None
    params: dict = {}

@app.get("/health")
def health():
    return {"status": "ok", "service": "a2a-policy-specialist", "process": "separate"}

@app.get("/.well-known/agent.json")
def agent_card():
    return {
        "name": "Campus Policy Specialist",
        "description": "Remote specialist for attendance, examination, fee and library policy evidence.",
        "url": "http://localhost:8100/a2a",
        "protocolVersion": "1.0.0",
        "preferredTransport": "JSONRPC",
        "capabilities": {"streaming": False},
        "defaultInputModes": ["text"],
        "defaultOutputModes": ["text"],
        "skills": [{"id": "policy-check", "name": "College policy evidence review", "description": "Reviews retrieved college policy passages and flags conflicts or missing evidence.", "tags": ["college", "policy", "rag"], "examples": ["Check the attendance circular evidence"]}]
    }

@app.post("/a2a")
def a2a(req: A2ARequest):
    params = req.params or {}
    message = params.get("message", {})
    query = " ".join(part.get("text", "") for part in message.get("parts", []) if part.get("kind") == "text")
    passages = (message.get("metadata", {}) or {}).get("retrieved_passages", [])
    evidence_text = "\n".join(
        f"[{p.get('source')} | {p.get('page_or_section')}] {p.get('text')}"
        for p in passages
    )
    # This remote specialist deliberately returns evidence-bound structured findings.
    if not passages:
        summary = "No retrieved policy evidence was supplied. I cannot verify this enquiry."
        missing = True
        conflicts = []
        facts = []
    else:
        summary = f"Reviewed {len(passages)} retrieved passage(s) for: {query}. Treat only the quoted passages as policy evidence."
        missing = len(evidence_text.strip()) < 80
        facts = [{"claim": p.get("text", "")[:350], "citation": f"{p.get('source')} — {p.get('page_or_section')}"} for p in passages]
        # Detect deliberately versioned contradictory policy statements in supplied passages.
        conflicts = []
        combined = evidence_text.lower()
        if "conflict-demo" in combined or ("minimum attendance" in combined and "attendance requirement" in combined and "75%" in combined and "80%" in combined):
            conflicts.append("Retrieved documents contain different attendance thresholds; staff must confirm which circular is currently effective.")
    result = {
        "specialist": "Campus Policy Specialist",
        "specialist_summary": summary,
        "supported_facts": facts,
        "missing_evidence": missing,
        "possible_conflicts": conflicts,
        "reviewed_at": datetime.now(timezone.utc).isoformat(),
        "evidence_received": len(passages)
    }
    task = {
        "id": req.id or str(uuid.uuid4()),
        "contextId": message.get("contextId", req.id or str(uuid.uuid4())),
        "status": {"state": "completed"},
        "artifacts": [{"artifactId": str(uuid.uuid4()), "name": "policy-specialist-findings", "parts": [{"kind": "text", "text": __import__("json").dumps(result)}]}]
    }
    return {"jsonrpc": "2.0", "id": req.id or str(uuid.uuid4()), "result": task}
