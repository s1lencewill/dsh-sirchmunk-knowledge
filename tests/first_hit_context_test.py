"""Fixed candidates for a before/after comparison without a provider or private corpus."""
import json
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "engine"))
import pipeline
import first_hit_context as windows
import source_card

CASES = [
    ("conditions", "试验温度为 25 °C。", "反应速率随 pH 升高而增大。", "仅在 pH 3.1–6.2 范围内观测到，未测试更高 pH。"),
    ("held-temperature", "Samples were kept at 4.5 °C.", "The measured signal increased.", "No increase was detected in the control."),
    ("held-heading", "校准已完成。", "信号升高。", "## 另一种体系\n信号降低。"),
]

CONTROLS = [
    ("self-contained", "A calibrated vessel was used.", "The sample was held at 298 K for 1 h.", "The trace was saved."),
    ("neighbour-attribution", "A prior study reported 310 K.", "Our sample was held at 298 K.", "Our thermometer was calibrated."),
]


def measure(cases=CASES):
    rows = []
    with tempfile.TemporaryDirectory() as tmp:
        for key, previous, hit, following in cases:
            root = Path(tmp, key)
            root.mkdir()
            text = "\n".join(("# 🌡", previous, hit, following))
            (root / "paper.md").write_bytes(text.replace("\n", "\r\n").encode("utf-8-sig"))
            manifest, _ = pipeline.build_snapshot(root, Path(tmp, key + "-job"))
            result = pipeline.finalize({"status": "partial", "candidates": [
                {"file": next(iter(manifest)), "snippets": [hit]}]}, manifest,
                {"libraryId": "sample", "query": "zzzz", "mode": "FAST"}, [])
            item, = result["evidence"]
            window = item.get("contextWindow", {})
            before = window.get("before", {}).get("text", "")
            after = window.get("after", {}).get("text", "")
            for side in ("before", "after"):
                if side in window:
                    part = window[side]
                    assert part["text"] == text[part["startChar"]:part["endChar"]]
            assert item["excerpt"] == text[item["startChar"]:item["endChar"]] == hit
            joined = before + hit + after
            covered = previous in before and (not after if key == "held-heading" else following in after)
            if cases is CONTROLS:
                covered = hit in joined
            rows.append({"case": key, "id": item["id"], "version": item["sourceVersion"],
                         "range": [item["startChar"], item["endChar"]], "warnings": result["warnings"],
                         "coverage": covered, "otherStudyInWindow": "A prior study" in joined,
                         "responseBytes": len(json.dumps(result, ensure_ascii=False).encode()),
                         "addedChars": len(before + after)})
    return rows


class FirstHitTests(unittest.TestCase):
    def test_fixed_candidates(self):
        for row in measure():
            with self.subTest(case=row["case"]):
                self.assertTrue(row["coverage"])

    def test_two_documents_share_budget_and_hits_are_reserved(self):
        text = "前文。核心。后文。"
        items = [dict(id=key, relativePath=key, sourceVersion="v", excerpt="核心。",
                      startChar=3, endChar=6, locationVerified=True, excerptSource="engine")
                 for key in ("a", "b")]
        proposals = {e["id"]: windows.propose(text, e) for e in items}
        windows.allocate(items, proposals, 6)
        self.assertEqual([e["contextWindow"]["before"]["text"] for e in items], ["前文。"] * 2)
        self.assertTrue(all(e["contextWindow"]["stops"]["after"] == "budget" for e in items))
        result = {"evidence": items, "padding": "a" * windows.RESPONSE_BYTES}
        windows.fit_response(result)
        self.assertEqual([e["excerpt"] for e in items], ["核心。"] * 2)
        self.assertTrue(all("contextWindow" not in e for e in items))

    def test_page_gap_inside_window_preserves_hit_page(self):
        record = {"pages": 2, "textSHA256": "v",
                  "pageMapSource": {"mappingVersion": 1, "auditTextSHA256": "v"},
                  "pageMap": [{"page": 1, "startLine": 1, "endLine": 2},
                              {"page": 2, "startLine": 4, "endLine": 5}]}
        self.assertEqual(source_card.location(2, 2, record=record)["pdfPage"], 1)
        self.assertEqual(source_card.location(1, 5, record=record)["pageSource"], "map-gap")
        record["pageMap"][1]["startLine"] = 3
        self.assertEqual(source_card.location(1, 5, record=record)["pdfPageEnd"], 2)

    def test_overlap_split_units_and_table_boundary(self):
        text = "在封闭容器内。读数为 25\n°C。未测高温。\n|时间|浓度|\n|5|99|"
        items = []
        for key, phrase in enumerate(("读数为 25", "未测高温。")):
            start = text.index(phrase)
            items.append(dict(id=str(key), excerpt=phrase, sourceVersion="v", relativePath="s.md",
                              locationVerified=True, excerptSource="engine", startChar=start,
                              endChar=start + len(phrase)))
        windows.allocate(items, {e["id"]: windows.propose(text, e) for e in items})
        self.assertEqual(items[0]["contextWindow"]["after"]["text"], "\n°C。")
        self.assertNotIn("contextWindow", items[1])
        self.assertNotIn("|", str(items))

    def test_eof_and_zero_budget(self):
        text = "Observed at 25\nK in the chamber"
        e = dict(id="1", excerpt="Observed at 25", sourceVersion="v", relativePath="s.md",
                 locationVerified=True, excerptSource="engine", startChar=0, endChar=14)
        proposals = {"1": windows.propose(text, e)}
        windows.allocate([e], proposals, 0)
        self.assertNotIn("contextWindow", e)
        windows.allocate([e], proposals)
        self.assertTrue(e["contextWindow"]["after"]["atFileEdge"])
        self.assertEqual(e["contextWindow"]["stops"], {"before": "file-edge", "after": "file-edge"})

    def test_failed_deep_exact_match_gets_adjacent_text(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp, "library")
            root.mkdir()
            (root / "study.md").write_text("Temperature was controlled.\nFirst trial.\nNO2 declined.\nLast trial.\nControls were excluded.", encoding="utf8")
            manifest, _ = pipeline.build_snapshot(root, Path(temp, "job"))
            result = pipeline.finalize({"status": "failed"}, manifest,
                                       {"libraryId": "x", "mode": "DEEP", "query": "NO₂"}, [])
            hit, = result["evidence"]
            self.assertEqual(hit["fallbackReason"], "exact-local-match")
            self.assertIn("Controls were excluded.", hit["contextWindow"]["after"]["text"])


if __name__ == "__main__":
    if "--measure" in sys.argv:
        print(json.dumps(measure(CONTROLS if "--controls" in sys.argv else CASES), indent=2))
    else:
        unittest.main()
