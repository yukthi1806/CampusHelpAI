# CampusHelp AI — Multi-Agent Systems with RAG

A GitHub-ready demonstration of a college helpdesk assistant that answers student questions from supplied college policy documents. It uses CrewAI agents, LangGraph workflow state/routing, a separate-process A2A specialist service, RAG with citations, a Streamlit interface, and n8n automation for intake, logging and approved email delivery.

> **Important:** All included college documents are fictional sample data for coursework. They are not actual CMRIT or VTU rules. Do not use the demo to make real academic, fee or examination decisions.

## 1. Problem statement

**Campus Helpdesk Assistant.** The application handles enquiries about attendance, examinations, fees and library rules. It retrieves relevant passages, asks a remote policy specialist to inspect the evidence, coordinates three CrewAI agents, flags missing evidence or conflicting circulars, and places exceptional cases in a human approval queue. Only a staff-approved answer is passed to n8n for email delivery.

## 2. Agent roles

| Agent | Responsibility |
|---|---|
| Student Enquiry Analyst | Classifies the question and identifies the facts needed. |
| College Policy Specialist | Interprets retrieved policy evidence and the remote A2A specialist findings. |
| Response Reviewer | Checks evidence, citations, confidence, conflicts and unsupported promises. |

The three agents are run as a sequential CrewAI crew. The remote specialist is a separate FastAPI process reached via an A2A JSON-RPC 2.0 `message/send` exchange using a message envelope, task status and text artifact. Its agent card is exposed at `/.well-known/agent.json`.

## 3. Architecture

```mermaid
flowchart TD
  A[Student question / n8n webhook] --> B[FastAPI]
  B --> C[LangGraph shared state]
  C --> D[RAG: TF-IDF retrieval]
  D --> E[Separate A2A policy specialist]
  E --> F[CrewAI: Enquiry Analyst]
  F --> G[CrewAI: Policy Specialist]
  G --> H[CrewAI: Response Reviewer]
  H --> I{Conflict, missing evidence, low confidence?}
  I -->|Yes| J[Streamlit staff approval/rejection]
  I -->|No| J
  J -->|Approved| K[n8n SMTP email]
  J -->|Rejected| L[Persist rejection; no email]
  K --> M[Test inbox]
  M --> N[IMAP receipt verification]
```

### Technology mapping

- **CrewAI:** three collaborating agents and sequential task context.
- **LangGraph:** typed shared workflow state and explicit retrieve → A2A → crew → review-gate nodes.
- **A2A:** JSON-RPC 2.0 request/response to a separate process on port 8100, plus an agent card.
- **RAG:** TF-IDF vector retrieval over Markdown, TXT and PDF documents. Retrieved passages carry source and page/section metadata.
- **Human-in-the-loop:** staff must approve or reject from the Streamlit review queue. Rejection never triggers email.
- **n8n:** enquiry webhook calls the application and returns/logs the outcome; approval webhook sends an SMTP email and logs the workflow result.
- **Receipt verification:** the API searches the configured test inbox over IMAP. A successful n8n SMTP node is not treated as proof of receipt.

## 4. Project structure

```text
CampusHelpAI/
├── app/
│   ├── agents.py             # CrewAI agents and tasks
│   ├── api.py                # FastAPI endpoints, decisions, IMAP verification
│   ├── config.py             # Environment configuration
│   ├── rag.py                # Document ingestion and retrieval
│   └── workflow.py           # LangGraph state and routing
├── a2a_service/server.py     # Separate-process remote specialist
├── docs/                     # Fictional sample policy documents + workflow_diagram.mmd
├── n8n/campushelp_workflow.json
├── evidence/                 # Add your own run screenshots here
├── streamlit_app.py
├── .env.example
└── requirements.txt
```

## 5. Prerequisites

- Python 3.10–3.12 recommended.
- Node.js and n8n (local npm, Docker or n8n Cloud).
- Ollama with a model such as `llama3.1:8b`, **or** an OpenAI API key.
- A test sender mailbox and a separate test inbox. For Gmail, create app passwords with 2-Step Verification; do not use your normal account password.

## 6. Setup

### Windows PowerShell

```powershell
cd CampusHelpAI
py -3.11 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
pip install -r requirements.txt
Copy-Item .env.example .env
```

If PowerShell blocks activation, run this once in the current terminal:

```powershell
Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass
.\.venv\Scripts\Activate.ps1
```

### macOS / Linux

```bash
cd CampusHelpAI
python3.11 -m venv .venv
source .venv/bin/activate
python -m pip install --upgrade pip
pip install -r requirements.txt
cp .env.example .env
```

### Configure the model

**Local Ollama (default):** install Ollama, then run:

```bash
ollama pull llama3.1:8b
ollama serve
```

Keep `LLM_PROVIDER=ollama`, `OLLAMA_MODEL=llama3.1:8b` in `.env`.

**OpenAI API:** set `LLM_PROVIDER=openai`, `OPENAI_API_KEY=...` and `OPENAI_MODEL=gpt-4o-mini` in `.env`.

## 7. Run the application (three terminals)

Terminal 1 — A2A specialist process:

```bash
python -m uvicorn a2a_service.server:app --host 0.0.0.0 --port 8100 --reload
```

Terminal 2 — main API and LangGraph/CrewAI application:

```bash
python -m uvicorn app.api:app --host 0.0.0.0 --port 8000 --reload
```

Terminal 3 — Streamlit GUI:

```bash
streamlit run streamlit_app.py
```

Open the Streamlit URL printed in the terminal (normally `http://localhost:8501`). Check `http://localhost:8000/health`, `http://localhost:8100/health`, and `http://localhost:8100/.well-known/agent.json`.

## 8. Configure n8n

1. Start n8n, normally at `http://localhost:5678`.
2. Import `n8n/campushelp_workflow.json` using **Workflows → Import from File**.
3. Open **Send Approved Email** and create/select an SMTP credential for your test sender. For Gmail use `smtp.gmail.com`, port `587`, STARTTLS, sender email and a Gmail app password. Replace the placeholder credential reference if the import does not let you select the credential automatically.
4. If n8n is running directly on your computer, `http://localhost:8000` may work in the HTTP Request nodes. If n8n is in Docker, use `http://host.docker.internal:8000` on Docker Desktop; on Linux configure a reachable host/gateway address. The A2A URL in the app `.env` must also be reachable from the API process.
5. Activate the workflow. Copy the **Production URL** of `Enquiry Webhook` into `N8N_ENQUIRY_WEBHOOK` and the **Production URL** of `Human Approval Webhook` into `N8N_APPROVAL_WEBHOOK` in `.env`. Restart the API.
6. For intake through n8n, POST JSON such as `{"question":"How many books can I borrow?","student_email":"your-test-inbox@gmail.com"}` to the enquiry webhook. The workflow invokes the API and returns its result. The Streamlit form calls the same API directly for a convenient local demo.
7. The approval webhook sends only the answer after staff approval. The email body includes the enquiry reference so IMAP can verify the exact message.

> The n8n workflow is exported but credentials and production webhook URLs are intentionally not included. Configure these in your own n8n instance. The workflow uses `host.docker.internal` as a Docker Desktop example; adjust it for your environment.

## 9. Email receipt verification

In `.env`, configure:

```env
IMAP_HOST=imap.gmail.com
IMAP_PORT=993
IMAP_USER=your-test-inbox@gmail.com
IMAP_PASSWORD=your-test-inbox-app-password
```

Use a test inbox you control. Approve a response from the staff tab, wait for delivery, then enter the enquiry ID under **Verify actual email receipt**. The application searches the inbox using IMAP for the subject and the unique enquiry reference. Only a matching inbox message returns `verified: true`. If the message is not found, check spam, credentials, the n8n SMTP execution and the recipient address, then retry.

## 10. Demonstration tests

1. **RAG citation:** ask “How many books can a student borrow?” Expected evidence: `05_library_rules.md`, section `## Borrowing`.
2. **A2A exchange:** open `http://localhost:8100/health`; submit an enquiry; inspect the returned `a2a_result` and `a2a_status` in the result expander/API response. This is an HTTP request to the separate process, not a mocked in-process function.
3. **Conflict handling:** ask “What is the minimum attendance required to appear for exams?” The sample knowledge base contains a 75% current circular and an 80% draft circular. The remote specialist flags the conflict and the workflow should require staff review. Do not silently select either threshold.
4. **Human approval:** approve the pending enquiry. Confirm that the record has a staff decision and n8n approval webhook is called.
5. **Human rejection:** submit another enquiry and reject it. Confirm the status is `rejected` and no approval email is triggered.
6. **Received email:** use a real SMTP test sender and a separate test inbox; verify the received message using the IMAP receipt check. Save a screenshot of the actual inbox and the verification result in `evidence/`.
7. **n8n logging:** inspect n8n execution history and `data/n8n_events.jsonl` for the email workflow log. A send-node success alone is not receipt evidence.

## 11. Quick retrieval tests

After installing dependencies, run `python -m unittest discover -s tests -v` to verify that library and attendance queries retrieve the expected sample sections.

The editable Mermaid diagram is also available at `docs/workflow_diagram.mmd`.

## 12. API endpoints

| Method | Endpoint | Purpose |
|---|---|---|
| GET | `/health` | API health check |
| POST | `/api/enquiry` | Run the LangGraph/CrewAI/RAG workflow |
| GET | `/api/enquiries` | List persisted enquiries |
| GET | `/api/enquiry/{id}` | Fetch one enquiry |
| POST | `/api/enquiry/{id}/decision` | Staff approve/reject; approval triggers n8n |
| POST | `/api/verify-email` | Verify receipt in test inbox using IMAP |
| POST | `/api/n8n-log` | Record n8n execution outcome |

## 13. GitHub submission

Before pushing:

- Keep `.env` out of Git; `.gitignore` already excludes it.
- Never commit API keys, SMTP passwords, app passwords, real student data or real circulars.
- Keep `.env.example` with placeholders only.
- Add your own genuine screenshots and email receipt proof to `evidence/` after running the app.
- Verify the app on your machine and record any environment-specific n8n URL changes.

```bash
git init
git add .
git status
git commit -m "Build CampusHelp AI multi-agent RAG helpdesk"
git branch -M main
git remote add origin https://github.com/YOUR-USERNAME/CampusHelpAI.git
git push -u origin main
```

## 14. Known implementation notes

- TF-IDF is used for lightweight local retrieval; it does not require an embedding API. Replace it with a persistent vector database/embedding model if your instructor expects semantic embeddings.
- The A2A service implements the JSON-RPC 2.0 `message/send` interaction, an A2A-style message envelope/task response and a discoverable agent card. The A2A specification evolves; if your instructor requires a specific official SDK or schema revision, confirm that revision and adapt the service accordingly.
- LLM output is not guaranteed to be valid JSON on every run. The workflow falls back to a human-review-required result when reviewer JSON cannot be parsed.
- `requires_human` is raised for missing evidence, A2A failure, conflict or low reviewer confidence. Staff can still inspect and approve ordinary answers.
- This repository is a coursework starter implementation. Run the complete demonstration and collect actual execution/email evidence before claiming the submission is fully verified.
