"""Local supplements go through snapshot ownership and original-byte verification."""
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "engine"))
import exact_lookup
import pipeline


class ExactLookupTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name) / "library"
        self.root.mkdir()
        self.work = Path(temp.name) / "job"

    def put(self, name, text):
        path = self.root / name
        path.write_text(text, encoding="utf-8")
        return path

    def run_query(self, query, worker=None, *, can_search=None, after_snapshot=None):
        manifest, warnings = pipeline.build_snapshot(self.root, self.work)
        if after_snapshot is not None:
            after_snapshot()
        files = {entry["relativePath"]: path for path, entry in manifest.items()}
        payload = {"status": "partial", "candidates": [
            {"file": files[name], "snippets": [excerpt]} for name, excerpt in (worker or {}).items()
        ]}
        return pipeline.finalize(payload, manifest, {"mode": "FAST", "query": query, "libraryId": "fixture"},
                                 warnings, can_search=can_search)

    def test_a_bare_figure_number_does_not_pick_a_paper_arbitrarily(self):
        self.put("a.txt", "Figure 3. A dry sample.\n")
        self.put("b.txt", "Figure 3. A wet sample.\n")
        result = self.run_query("Figure 3")
        self.assertEqual(result["evidence"], [])

    def test_figure_with_a_specific_term_can_disambiguate(self):
        self.put("a.txt", "Figure 3. SO2 measurements in a dry vessel.\n")
        self.put("b.txt", "Figure 3. A wet sample.\n")
        result = self.run_query("Figure 3 for SO₂")
        self.assertEqual([item["relativePath"] for item in result["evidence"]], ["a.txt"])

    def test_a_numbered_figure_match_cannot_copy_another_papers_page(self):
        self.put("a.txt", "PDF page 1\nProse mentions Fig. 2.3.\n\nPDF page 2\n"
                          "Fig. 2 | The target curve.\n\nPDF page 3\nFig. 20 | Unrelated.\n")
        item, = self.run_query("Fig. 2")["evidence"]
        self.assertEqual(item["excerpt"], "Fig. 2 | The target curve.")
        self.assertEqual(item["pageHint"], 2)
        self.assertEqual(item["fallbackReason"], "exact-local-match")

    def test_snapshot_offset_points_to_the_body_even_when_the_quote_repeats(self):
        line = "The NO2 result was replicated. 😀"
        text = "\ufeff---\r\nabstract: |\r\n  " + line + "\r\n---\r\n\r\n" + line + "\r\n"
        source = self.root / "replicated.md"
        source.write_bytes(text.encode("utf-8"))
        item, = self.run_query("NO₂")["evidence"]
        normalized = text.removeprefix("\ufeff").replace("\r\n", "\n")
        self.assertEqual(item["startLine"], 6)
        self.assertEqual(item["startChar"], normalized.rfind(line))
        self.assertEqual(normalized[item["startChar"]:item["endChar"]], line)

    def test_doi_parentheses_are_part_of_an_exact_identifier(self):
        self.put("target.txt", "DOI: 10.5555/study(a).\n")
        self.put("different.txt", "DOI: 10.5555/study(ab).\n")
        evidence = self.run_query("See (10.5555/study(a)).")["evidence"]
        self.assertEqual([item["relativePath"] for item in evidence], ["target.txt"])

    def test_novel_comparison_anchor_outranks_repetitions_of_a_returned_term(self):
        quote = "NO2 was measured in a humid cell."
        self.put("first.txt", quote + "\n")
        self.put("repeat1.txt", "NO2 reaction kinetics and measured rate in a humid cell.\n")
        self.put("repeat2.txt", "NO2 measured reaction rate in a second humid cell.\n")
        self.put("second.txt", "O3 was tested in a dry cell.\n")
        evidence = self.run_query("Compare NO2 and O3 measured reaction rates",
                                  {"first.txt": quote})["evidence"]
        self.assertEqual([item["relativePath"] for item in evidence[:2]], ["first.txt", "second.txt"])
        self.assertEqual(len(evidence), 3)

    def test_original_changed_after_snapshot_cannot_be_quoted(self):
        self.put("a.txt", "SO2 was measured under vacuum.\n")
        result = self.run_query("SO2", after_snapshot=lambda: self.put("a.txt", "SO2 was not measured.\n"))
        self.assertEqual(result["evidence"], [])

    def test_exhausted_budget_preserves_engine_evidence(self):
        quote = "SO2 was measured under vacuum."
        self.put("a.txt", quote + "\n")
        self.put("b.txt", "SO2 was never measured.\n")
        result = self.run_query("SO2", {"a.txt": quote}, can_search=lambda: False)
        self.assertEqual([item["excerptSource"] for item in result["evidence"]], ["engine"])
        self.assertTrue(any(warning.startswith("EXACT_LOCAL_RECALL_LIMITED") for warning in result["warnings"]))

    def test_incomplete_scan_cannot_claim_a_unique_figure(self):
        text = "Figure 3. An apparently unique match.\n"
        self.put("a.txt", text)
        self.put("b.txt", text)
        with patch.object(exact_lookup, "MAX_BYTES", len(text.encode()) + 1):
            result = self.run_query("Figure 3")
        self.assertEqual(result["evidence"], [])
        self.assertTrue(any(warning.startswith("EXACT_LOCAL_RECALL_LIMITED") for warning in result["warnings"]))


if __name__ == "__main__":
    unittest.main()
