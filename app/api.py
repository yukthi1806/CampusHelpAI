from fastapi import FastAPI, HTTPException
from pydantic import BaseModel
from datetime import datetime, timezone
from pathlib import Path
import json, uuid, os, imaplib, email
from app.workflow import process_enquiry
from app.config import DATA_DIR, N8N_APPROVAL_WEBHOOK
import requests

app = FastAPI(title="CampusHelp AI API", version="1.0.0")
DB = DATA_DIR / "enquiries.json"

def read_db():
    if DB.exists():
        try: return json.loads(DB.read_text(encoding="utf-8"))
        except Exception: return {}
    return {}

def write_db(data):
    DB.write_text(json.dumps(data, indent=2), encoding="utf-8")

class Enquiry(BaseModel):
    question: str
    student_email: str = "student@example.edu"

class Decision(BaseModel):
    decision: str
    staff_name: str = "Faculty Reviewer"
    staff_comment: str = ""

class EmailVerify(BaseModel):
    enquiry_id: str

@app.get("/health")
def health(): return {"status": "ok", "service": "campushelp-api"}

@app.post("/api/enquiry")
def create_enquiry(body: Enquiry):
    if len(body.question.strip()) < 5: raise HTTPException(400, "Please enter a complete question.")
    enquiry_id = str(uuid.uuid4())
    try:
        result = process_enquiry(enquiry_id, body.question.strip())
    except Exception as exc:
        raise HTTPException(500, f"Workflow failed: {exc}")
    record = {
        "enquiry_id": enquiry_id, "question": body.question.strip(), "student_email": body.student_email,
        "answer": result.get("answer", ""), "citations": result.get("citations", []),
        "passages": result.get("passages", []), "a2a_result": result.get("a2a_result", {}),
        "a2a_status": result.get("a2a_status", "unknown"), "agents": (result.get("crew_result") or {}).get("agents", []),
        "conflict_detected": result.get("conflict_detected", False), "missing_evidence": result.get("missing_evidence", False),
        "requires_human": result.get("requires_human", True), "escalation_reason": result.get("escalation_reason", ""),
        "confidence": result.get("confidence", 0.0), "status": result.get("status", "pending_approval"),
        "created_at": datetime.now(timezone.utc).isoformat(), "decision": None
    }
    db = read_db(); db[enquiry_id] = record; write_db(db)
    return record

@app.get("/api/enquiries")
def list_enquiries(): return list(read_db().values())

@app.get("/api/enquiry/{enquiry_id}")
def get_enquiry(enquiry_id: str):
    record = read_db().get(enquiry_id)
    if not record: raise HTTPException(404, "Enquiry not found")
    return record

@app.post("/api/enquiry/{enquiry_id}/decision")
def decide(enquiry_id: str, body: Decision):
    decision = body.decision.lower()
    if decision not in {"approve", "reject"}: raise HTTPException(400, "Decision must be approve or reject")
    db = read_db(); record = db.get(enquiry_id)
    if not record: raise HTTPException(404, "Enquiry not found")
    record["decision"] = {"decision": decision, "staff_name": body.staff_name, "comment": body.staff_comment, "at": datetime.now(timezone.utc).isoformat()}
    record["status"] = "approved_waiting_email" if decision == "approve" else "rejected"
    db[enquiry_id] = record; write_db(db)
    if decision == "approve":
        if not N8N_APPROVAL_WEBHOOK:
            record["email_status"] = "not_triggered: configure N8N_APPROVAL_WEBHOOK"
        else:
            try:
                r = requests.post(N8N_APPROVAL_WEBHOOK, json={"enquiry_id": enquiry_id, "to": record["student_email"], "subject": "Campus Helpdesk response", "body": record["answer"], "approved_by": body.staff_name}, timeout=15)
                r.raise_for_status(); record["email_status"] = "n8n_triggered"
            except Exception as exc: record["email_status"] = f"n8n_trigger_failed: {exc}"
        db[enquiry_id] = record; write_db(db)
    return record

@app.post("/api/n8n-log")
def n8n_log(payload: dict):
    log_path = DATA_DIR / "n8n_events.jsonl"
    with log_path.open("a", encoding="utf-8") as f:
        f.write(json.dumps({"at": datetime.now(timezone.utc).isoformat(), **payload}) + "\n")
    return {"logged": True}

@app.post("/api/verify-email")
def verify_email(body: EmailVerify):
    record = read_db().get(body.enquiry_id)
    if not record: raise HTTPException(404, "Enquiry not found")
    host, user, password = os.getenv("IMAP_HOST", "imap.gmail.com"), os.getenv("IMAP_USER", ""), os.getenv("IMAP_PASSWORD", "")
    if not user or not password: return {"verified": False, "reason": "Configure IMAP_USER and IMAP_PASSWORD in .env to verify inbox receipt."}
    try:
        mail = imaplib.IMAP4_SSL(host, int(os.getenv("IMAP_PORT", "993")))
        mail.login(user, password); mail.select("INBOX")
        since = datetime.now().strftime("%d-%b-%Y")
        status, data = mail.search(None, "SINCE", since)
        ids = data[0].split() if data and data[0] else []
        found = False; matched_subject = None
        for msg_id in reversed(ids[-100:]):
            _, msg_data = mail.fetch(msg_id, "(RFC822)")
            raw = msg_data[0][1]
            msg = email.message_from_bytes(raw)
            subject = str(email.header.make_header(email.header.decode_header(msg.get("Subject", ""))))
            body_text = ""
            if msg.is_multipart():
                for part in msg.walk():
                    if part.get_content_type() == "text/plain":
                        body_text += (part.get_payload(decode=True) or b"").decode(errors="ignore")
            else: body_text = (msg.get_payload(decode=True) or b"").decode(errors="ignore")
            if "Campus Helpdesk response" in subject and body_text and record["enquiry_id"][:8] in body_text:
                found = True; matched_subject = subject; break
        mail.logout()
        record["email_receipt_verified"] = found
        record["email_verified_at"] = datetime.now(timezone.utc).isoformat() if found else None
        db = read_db(); db[body.enquiry_id] = record; write_db(db)
        return {"verified": found, "subject": matched_subject, "method": "IMAP inbox search", "note": "Receipt is verified only when the message is found in the configured inbox."}
    except Exception as exc:
        return {"verified": False, "reason": str(exc)}
