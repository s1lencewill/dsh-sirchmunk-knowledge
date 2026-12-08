"""Replay fixed worker results through the real snapshot and citation pipeline.

The fixtures reproduce coverage failures with invented papers. FAST and DEEP
labels exercise both entry paths; the recorded candidates replace model calls.
"""
import argparse
import asyncio
import json
from pathlib import Path
import sys
import tempfile
import time

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "engine"))
from evidence import digest, normalised_text
import pipeline


CASES = {
    "missed-body": {
        "query": "How was SO₂ measured by stopped flow?",
        "documents": {
            "review.md": "# Review\n\nSeveral studies discuss sulfur oxidation.",
            "experiment.txt": "PDF page 1\n\nThe SO2 uptake was measured by stopped flow at 298 K.",
            "unrelated.md": "# Archive\n\nA different experiment measured COSO2Cl.",
        },
        "worker": {"review.md": "Several studies discuss sulfur oxidation."},
        "required": {"experiment.txt": "stopped flow at 298 K"},
        "forbidden": {"unrelated.md"},
    },
    "missed-caption": {
        "query": "What time range does Figure S2 report?",
        "documents": {
            "paper.txt": "PDF page 1\n\nSignal was recorded in a sealed vessel.\n\n"
                         "PDF page 2\n\nFig. S2 | Response curve for 10 to 40 seconds.",
            "other.txt": "PDF page 1\n\nFigure S20 | A different instrument calibration.",
        },
        "worker": {"paper.txt": "Signal was recorded in a sealed vessel."},
        "required": {"paper.txt": "10 to 40 seconds"},
        "forbidden": {"other.txt"},
    },
    "missing-comparison-side": {
        "query": "Compare the measured reaction conditions for NO₂ and O₃.",
        "documents": {
            "nitrogen.txt": "PDF page 1\n\nNO2 reacts in a humid cell at 290 K.",
            "ozone.txt": "PDF page 1\n\nO3 reacts in a dry cell at 310 K.",
            "bibliography.md": "# Archive\n\n## References\n\nO3 reacts in a dry cell at 310 K.",
        },
        "worker": {"nitrogen.txt": "NO2 reacts in a humid cell at 290 K."},
        "required": {"nitrogen.txt": "humid cell at 290 K", "ozone.txt": "dry cell at 310 K"},
        "forbidden": {"bibliography.md"},
    },
    "doi-vs-reference": {
        "query": "10.5555/synthetic.2026",
        "documents": {
            "study.txt": "PDF page 1\n\nDOI: 10.5555/synthetic.2026\n\nThe run lasted five minutes.",
            "review.txt": "PDF page 1\n\nPrevious work is listed below.\n\nREFERENCES\n"
                          "Study. 10.5555/synthetic.2026",
        },
        "worker": {},
        "required": {"study.txt": "DOI: 10.5555/synthetic.2026"},
        "forbidden": {"review.txt"},
    },
    "short-cjk": {
        "query": "水解",
        "documents": {"notes.md": "# 方法\n\n在密闭容器中记录水解反应。"},
        "worker": {},
        "required": {"notes.md": "密闭容器中记录水解反应"},
        "forbidden": set(),
    },
    "no-answer": {
        "query": "Does Figure 7 give an uncertainty for CF₄?",
        "documents": {"notes.txt": "PDF page 1\n\nFigure 70 | An unrelated record on CF4Cl."},
        "worker": {},
        "required": {},
        "forbidden": {"notes.txt"},
    },
}


def located(source, citation):
    content = source.read_bytes()
    text = normalised_text(content)
    start, end = citation["startChar"], citation["endChar"]
    return (0 <= start < end <= len(text)
            and text[start:end] == citation["excerpt"]
            and text.count("\n", 0, start) + 1 == citation["startLine"]
            and text.count("\n", 0, end) + 1 == citation["endLine"]
            and digest(content) == citation["sourceVersion"]
            and citation.get("locationVerified") is True)


async def run_case(case_id, fixture, mode, directory):
    root = directory / case_id / mode / "library"
    root.mkdir(parents=True)
    for name, source in fixture["documents"].items():
        (root / name).write_text(source + "\n", encoding="utf-8")

    calls = 0

    async def replay(child):
        nonlocal calls
        calls += 1
        files = Path(child["snapshotDir"])
        return {"status": "partial", "candidates": [
            {"file": str(files / name), "snippets": [quote]}
            for name, quote in fixture["worker"].items()
        ]}

    start = time.perf_counter()
    result = await pipeline.run_local({
        "mode": mode, "query": fixture["query"], "libraryId": "retrieval-fixtures",
        "root": str(root), "workDir": str(root.parent / "job"),
    }, replay)
    elapsed_ms = round((time.perf_counter() - start) * 1000, 2)
    evidence = result.get("evidence", [])
    verified = [item for item in evidence if item["relativePath"] in fixture["documents"]
                and located(root / item["relativePath"], item)]
    files = {item["relativePath"] for item in verified}
    required = fixture["required"]
    coverage = {name for name, phrase in required.items()
                if any(item["relativePath"] == name and phrase in item["excerpt"] for item in verified)}
    forbidden = sorted({item["relativePath"] for item in evidence} & fixture["forbidden"])
    return {
        "case": case_id, "mode": mode, "expectedDocuments": len(required),
        "recalledDocuments": len(files & required.keys()), "coveredPassages": len(coverage),
        "missingPassages": sorted(required.keys() - coverage), "verifiedLocations": len(verified),
        "citations": len(evidence), "unexpectedDocuments": forbidden,
        "elapsedMs": elapsed_ms, "workerReplays": calls,
        "passed": (result["status"] == "partial" and calls == 1 and len(coverage) == len(required)
                   and len(verified) == len(evidence) and not forbidden),
    }


async def evaluate():
    with tempfile.TemporaryDirectory(prefix="dsh-retrieval-eval-") as path:
        directory = Path(path)
        return [await run_case(case, fixture, mode, directory)
                for mode in ("FAST", "DEEP") for case, fixture in CASES.items()]


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true", help="exit 1 when a case misses required evidence")
    args = parser.parse_args()
    rows = asyncio.run(evaluate())
    print(json.dumps({"backend": "fixed-worker-replay", "providerCalls": 0, "cases": rows},
                     indent=2, ensure_ascii=True))
    sys.exit(int(args.check and not all(row["passed"] for row in rows)))
