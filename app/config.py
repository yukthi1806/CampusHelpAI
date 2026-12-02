import os
from pathlib import Path
from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parents[1]
load_dotenv(ROOT / ".env")

LLM_PROVIDER = os.getenv("LLM_PROVIDER", "ollama").lower()
OLLAMA_MODEL = os.getenv("OLLAMA_MODEL", "llama3.1:8b")
OLLAMA_BASE_URL = os.getenv("OLLAMA_BASE_URL", "http://localhost:11434")
OPENAI_API_KEY = os.getenv("OPENAI_API_KEY", "")
OPENAI_MODEL = os.getenv("OPENAI_MODEL", "gpt-4o-mini")
APP_API_URL = os.getenv("APP_API_URL", "http://localhost:8000")
A2A_SPECIALIST_URL = os.getenv("A2A_SPECIALIST_URL", "http://localhost:8100/a2a")
N8N_ENQUIRY_WEBHOOK = os.getenv("N8N_ENQUIRY_WEBHOOK", "")
N8N_APPROVAL_WEBHOOK = os.getenv("N8N_APPROVAL_WEBHOOK", "")
DATA_DIR = Path(os.getenv("DATA_DIR", str(ROOT / "data")))
DOCS_DIR = ROOT / "docs"
DATA_DIR.mkdir(parents=True, exist_ok=True)


def crewai_llm():
    """Return a CrewAI/LiteLLM model identifier. Ollama runs locally by default."""
    if LLM_PROVIDER == "openai":
        if not OPENAI_API_KEY:
            raise RuntimeError("OPENAI_API_KEY is missing. Add it to .env.")
        return f"openai/{OPENAI_MODEL}"
    return f"ollama/{OLLAMA_MODEL}"
