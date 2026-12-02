import unittest
from pathlib import Path
from app.rag import CollegeKnowledgeBase

class RAGRetrievalTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.kb = CollegeKnowledgeBase(Path(__file__).resolve().parents[1] / "docs")

    def test_library_query_retrieves_borrowing_section(self):
        hits = self.kb.retrieve("How many books can a student borrow?", k=5)
        self.assertTrue(hits)
        self.assertEqual(hits[0]["source"], "05_library_rules.md")
        self.assertIn("Borrowing", hits[0]["page_or_section"])

    def test_attendance_query_retrieves_both_circulars(self):
        hits = self.kb.retrieve("minimum attendance required for semester examination", k=5)
        sources = {h["source"] for h in hits}
        self.assertIn("01_attendance_policy.md", sources)
        self.assertIn("02_attendance_revision_conflict_demo.md", sources)

if __name__ == "__main__":
    unittest.main()
