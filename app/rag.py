from dataclasses import dataclass, asdict
from pathlib import Path
import re
from typing import List
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import cosine_similarity
from pypdf import PdfReader

@dataclass
class Passage:
    text: str
    source: str
    page_or_section: str
    score: float = 0.0

class CollegeKnowledgeBase:
    """Small, transparent TF-IDF RAG index over supplied TXT/MD/PDF documents."""
    def __init__(self, docs_dir: Path):
        self.docs_dir = Path(docs_dir)
        self.passages: List[Passage] = []
        self.vectorizer = TfidfVectorizer(stop_words="english", ngram_range=(1, 2))
        self.matrix = None
        self._load()

    def _split_sections(self, text: str, source: str):
        sections = re.split(r"\n(?=#{1,3}\s)|\n(?=SECTION\s+\d+)|\n(?=POLICY\s+\d+)", text)
        for idx, section in enumerate(sections, 1):
            clean = " ".join(section.split())
            if len(clean) > 35:
                heading = section.strip().splitlines()[0][:100]
                yield Passage(clean, source, heading or f"Section {idx}")

    def _load(self):
        for path in sorted(self.docs_dir.glob("**/*")):
            if path.suffix.lower() in {".txt", ".md"}:
                text = path.read_text(encoding="utf-8")
                self.passages.extend(self._split_sections(text, path.name))
            elif path.suffix.lower() == ".pdf":
                reader = PdfReader(str(path))
                for page_no, page in enumerate(reader.pages, 1):
                    text = page.extract_text() or ""
                    for p in self._split_sections(text, path.name):
                        p.page_or_section = f"Page {page_no}"
                        self.passages.append(p)
        if self.passages:
            self.matrix = self.vectorizer.fit_transform([p.text for p in self.passages])

    def retrieve(self, query: str, k: int = 4) -> list[dict]:
        if not self.passages or self.matrix is None:
            return []
        q = self.vectorizer.transform([query])
        scores = cosine_similarity(q, self.matrix).ravel()
        order = scores.argsort()[::-1][:k]
        results = []
        for i in order:
            if scores[i] <= 0:
                continue
            p = self.passages[int(i)]
            results.append({**asdict(p), "score": round(float(scores[i]), 4)})
        return results
