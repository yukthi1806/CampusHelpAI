from typing import TypedDict, Any
from langgraph.graph import StateGraph, END
import requests, json, re
from app.config import A2A_SPECIALIST_URL
from app.rag import CollegeKnowledgeBase
from app.agents import run_helpdesk_crew

class HelpdeskState(TypedDict, total=False):
    enquiry_id: str
    question: str
    passages: list[dict]
    a2a_result: dict
    a2a_status: str
    crew_result: dict
    answer: str
    citations: list[dict]
    conflict_detected: bool
    missing_evidence: bool
    escalation_reason: str
    requires_human: bool
    status: str
    confidence: float

kb = CollegeKnowledgeBase(__import__('pathlib').Path(__file__).resolve().parents[1] / "docs")

def retrieve_node(state: HelpdeskState):
    passages = kb.retrieve(state["question"], k=5)
    return {"passages": passages, "missing_evidence": not bool(passages)}

def a2a_node(state: HelpdeskState):
    payload = {"jsonrpc": "2.0", "method": "message/send", "id": state["enquiry_id"], "params": {"message": {"messageId": state["enquiry_id"], "role": "user", "parts": [{"kind": "text", "text": state["question"]}], "metadata": {"retrieved_passages": state.get("passages", [])}}}}
    try:
        response = requests.post(A2A_SPECIALIST_URL, json=payload, timeout=20)
        response.raise_for_status()
        task = response.json().get("result", {})
        artifact_text = ""
        for artifact in task.get("artifacts", []):
            for part in artifact.get("parts", []):
                if part.get("kind") == "text": artifact_text += part.get("text", "")
        import json
        specialist_result = json.loads(artifact_text) if artifact_text else {}
        return {"a2a_result": specialist_result, "a2a_status": task.get("status", {}).get("state", "completed")}
    except Exception as exc:
        return {"a2a_result": {"specialist_summary": "Remote specialist unavailable", "missing_evidence": True, "possible_conflicts": [], "error": str(exc)}, "a2a_status": "failed", "missing_evidence": True}

def crew_node(state: HelpdeskState):
    result = run_helpdesk_crew(state["question"], state.get("passages", []), state.get("a2a_result", {}))
    raw = result["raw_crew_output"]
    # CrewAI output may be fenced or include explanatory text; extract the last JSON object.
    parsed = None
    for candidate in re.findall(r"\{[\s\S]*\}", raw):
        try:
            parsed = json.loads(candidate)
        except Exception:
            continue
    if not parsed:
        parsed = {"answer": raw, "citations": [], "conflict_detected": False, "missing_evidence": not bool(state.get("passages")), "escalation_reason": "Reviewer output was not valid JSON; staff review required.", "confidence": 0.4}
    citations = parsed.get("citations", []) or [f"{p['source']} — {p['page_or_section']}" for p in state.get("passages", [])]
    return {"crew_result": result, "answer": parsed.get("answer", raw), "citations": citations, "conflict_detected": bool(parsed.get("conflict_detected", False)), "missing_evidence": bool(parsed.get("missing_evidence", False)) or not bool(state.get("passages")), "escalation_reason": parsed.get("escalation_reason", ""), "confidence": float(parsed.get("confidence", 0.5))}

def decision_node(state: HelpdeskState):
    remote_conflicts = (state.get("a2a_result") or {}).get("possible_conflicts", [])
    conflict = state.get("conflict_detected", False) or bool(remote_conflicts)
    missing = state.get("missing_evidence", False) or bool((state.get("a2a_result") or {}).get("missing_evidence", False))
    low_confidence = state.get("confidence", 0) < 0.65
    requires = conflict or missing or low_confidence or state.get("a2a_status") != "success"
    reasons = []
    if conflict: reasons.append("Conflicting policy evidence: " + "; ".join(remote_conflicts))
    if missing: reasons.append("Insufficient retrieved evidence")
    if low_confidence: reasons.append("Reviewer confidence below 0.65")
    if state.get("a2a_status") != "success": reasons.append("A2A specialist could not be reached")
    return {"conflict_detected": conflict, "requires_human": requires, "status": "pending_approval" if requires else "ready_for_approval", "escalation_reason": "; ".join(filter(None, [state.get("escalation_reason", ""), *reasons]))}

def build_graph():
    graph = StateGraph(HelpdeskState)
    graph.add_node("retrieve", retrieve_node)
    graph.add_node("a2a_specialist", a2a_node)
    graph.add_node("crew_agents", crew_node)
    graph.add_node("review_gate", decision_node)
    graph.set_entry_point("retrieve")
    graph.add_edge("retrieve", "a2a_specialist")
    graph.add_edge("a2a_specialist", "crew_agents")
    graph.add_edge("crew_agents", "review_gate")
    graph.add_edge("review_gate", END)
    return graph.compile()

workflow = build_graph()

def process_enquiry(enquiry_id: str, question: str) -> dict:
    return workflow.invoke({"enquiry_id": enquiry_id, "question": question})
