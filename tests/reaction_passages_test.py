import hashlib
from pathlib import Path
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "engine"))
import pipeline
from reaction_passages import focus, windows


QUERY = "水相臭氧氧化亚硫酸的速率如何随 pH 变化？"
TITLE = "Aqueous oxidation of sulfite by ozone"
DATA = ("We measured second-order rate constants for the oxidation of sulfite by ozone.\n"
        "Figure 17 shows the rate constants as a function of pH at 15 °C and 27 °C.\n"
        "Rates increased with pH under the conditions of this experiment.")
CONTROL = "Separate experiments measured ozone self-decomposition. Ozone decayed faster at pH 5 than at pH 3."


class ReactionPassagesTest(unittest.TestCase):
    def search(self, text, snippet, query=QUERY, changed=False):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "untitled.md"
            raw = text.replace("\n", "\r\n").encode("utf-8-sig")
            path.write_bytes(raw)
            manifest = {str(path): {"source": str(path), "relativePath": path.name, "bytes": len(raw),
                                    "version": hashlib.sha256(raw).hexdigest()}}
            if changed:
                path.write_bytes(raw + b"changed")
            result = pipeline.finalize({"status": "partial", "candidates": [{
                "file": str(path), "snippets": [snippet]}]}, manifest,
                {"libraryId": "fixture", "query": query, "mode": "FAST"}, [])
        for hit in result["evidence"]:
            self.assertEqual(text[hit["startChar"]:hit["endChar"]], hit["excerpt"])
            self.assertEqual(text[:hit["startChar"]].count("\n") + 1, hit["startLine"])
            self.assertTrue(hit["locationVerified"])
        return result["evidence"]

    def test_recover_unsampled_experiment_and_keep_its_real_coordinates(self):
        text = "\n\n".join((TITLE, "实验记录 🧪", CONTROL, DATA, "# References", DATA))
        hits = self.search(text, CONTROL)
        self.assertEqual(len(hits), 1)
        self.assertEqual(hits[0]["startChar"], text.index(DATA))
        self.assertEqual(hits[0]["excerpt"], DATA)
        self.assertEqual(hits[0]["fallbackReason"], "same-document-measurement")
        self.assertEqual(hits[0]["excerptSource"], "source-window")

    def test_already_returned_experiment_keeps_engine_origin(self):
        hits = self.search(TITLE + "\n\n" + DATA, DATA)
        self.assertEqual([(x["excerpt"], x["excerptSource"]) for x in hits], [(DATA, "engine")])

    def test_control_only_and_original_version_change(self):
        self.assertFalse(self.search(TITLE + "\n\n" + CONTROL, CONTROL))
        self.assertFalse(self.search(DATA, CONTROL, changed=True))
        # The control is relevant to a question explicitly about ozone self-decomposition.
        hits = self.search(TITLE + "\n\n" + CONTROL, CONTROL, "臭氧自分解如何随 pH 变化？")
        self.assertEqual(hits[0]["excerpt"], CONTROL)

    def test_other_oxidant_is_not_a_substitute_even_in_target_paper(self):
        other = "Hydrogen peroxide oxidized sulfite. Its measured reaction rate increased with pH."
        self.assertEqual(windows(TITLE + "\n\n" + other, focus(QUERY), 2), [])

    def test_independent_reaction_temperature_and_null_result(self):
        question = "温度如何影响二氧化氮反应速率？"
        data = "The measured reaction rate of nitrogen dioxide was independent of temperature."
        self.assertEqual(windows(data, focus(question), 2), [(0, data)])
        self.assertFalse(windows(data, focus(question), 2, lambda: False))

    def test_range_alone_and_non_body_mentions_do_not_qualify(self):
        text = "\n".join(("---", "title: " + DATA.replace("\n", " "), "---", TITLE,
                          "We measured the rate between pH 3 and pH 6.",
                          "```", DATA, "```", "References", DATA))
        self.assertFalse(windows(text, focus(QUERY), 2))
        self.assertIsNone(focus("臭氧的溶解度如何随 pH 变化？"))


if __name__ == "__main__":
    unittest.main()
