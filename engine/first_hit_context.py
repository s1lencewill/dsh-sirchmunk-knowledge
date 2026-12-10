"""Bounded adjacent quotations. The verified hit keeps its own range and identity."""
import json
import re
from collections import defaultdict

SIDE_LIMIT = 240
ADDED_LIMIT = 1440
TEXT_LIMIT = 12000
RESPONSE_BYTES = 128 * 1024
END = re.compile(r"""(?:[。！？!?]|\.(?=\s|$))["'”’）)]*""")
BOUNDARY = re.compile(
    r"^\s*(?:#{1,6}(?:\s|$)|`{3}|~{3}|---\s*$|(?:\d+(?:\.\d+)*[.)]?\s+)?(?:references|bibliography|参考文献|"
    r"results|discussion|methods|conclusions?|introduction)(?:\s+and\s+discussion)?\s*[:：]?\s*$|"
    r"(?:table|figure|fig\.)\s+\d|[图表]\s*\d|PDF page \d+\s*$)|"
    r"\||\t|\S {3,}\S", re.I)


def neighbour(text, item, before):
    anchor = item["startChar"] if before else item["endChar"]
    lo = max(0, anchor - SIDE_LIMIT) if before else anchor
    hi = anchor if before else min(len(text), anchor + SIDE_LIMIT)
    if lo == hi:
        return None, "file-edge"
    # Never start interpreting a row/heading from an offset in the middle of it.
    first = text.rfind("\n", 0, lo) + 1
    last = text.find("\n", hi)
    last = len(text) if last < 0 else last
    if last - first > 6 * SIDE_LIMIT:
        return None, "length-limit"
    stop = "file-edge" if (lo == 0 if before else hi == len(text)) else "length-limit"
    for match in re.finditer(r"[^\n]+|(?<=\n)(?=\n)", text[first:last]):
        if match.group().strip() and not BOUNDARY.search(match.group()):
            continue
        a, b = first + match.start(), first + match.end()
        if before and a < anchor and b >= lo:
            lo, stop = max(lo, min(b, anchor)), "structure"
        elif not before and b > anchor and a <= hi:
            hi, stop = min(hi, max(a, anchor)), "structure"
            break
    raw = text[lo:hi]
    if before:
        # Last sentence (or prefix of a sentence containing the hit). Ignore its own closing period.
        prefix = raw.rstrip()
        for ending in reversed(list(END.finditer(prefix))):
            if ending.end() < len(prefix):
                lo += ending.end()
                stop = "sentence"
                break
    else:
        ending = END.search(raw)
        if ending:
            hi = lo + ending.end()
            stop = "sentence"
    content = text[lo:hi]
    if not content.strip() or stop == "length-limit":
        return None, stop
    return {"text": content, "startChar": lo, "endChar": hi,
            "startLine": text.count("\n", 0, lo) + 1,
            "endLine": text.count("\n", 0, hi - 1) + 1,
            "atFileEdge": lo == 0 if before else hi == len(text),
            "truncated": stop == "structure" and not END.search(content.rstrip()[-1:])}, stop


def propose(text, item):
    if not item["locationVerified"] or item.get("structureType") in ("metadata", "code", "references"):
        return {}
    if item["excerptSource"] == "source-window" and len(item["excerpt"]) >= 2 * SIDE_LIMIT:
        return {}
    return {side: neighbour(text, item, side == "before") for side in ("before", "after")}


def allocate(evidence, proposals, added_limit=ADDED_LIMIT):
    """Reserve every core first, then offer each quotation one side per pass."""
    remaining = min(added_limit, TEXT_LIMIT - sum(len(e["excerpt"]) for e in evidence))
    occupied = defaultdict(list)
    choices = []
    for item in evidence:
        ranges = occupied[item["relativePath"], item["sourceVersion"]]
        ranges.append((item["startChar"], item["endChar"]))
        pending = proposals.get(item["id"])
        if not pending:
            continue
        first = "before" if END.search(item["excerpt"].rstrip()[-1:]) else "after"
        second = "after" if first == "before" else "before"
        order = [s for s in (first, second) if pending[s][0]]
        window = {"source": "parent-verified", "stops": {s: result[1] for s, result in pending.items()}}
        choices.append((item, ranges, pending, order, window))
    for index in (0, 1):
        for item, ranges, pending, order, window in choices:
            if index >= len(order):
                continue
            side = order[index]
            part = pending[side][0]
            lo, hi = part["startChar"], part["endChar"]
            if any(lo < b and hi > a for a, b in ranges):
                window["stops"][side] = "overlap"
            elif hi - lo > remaining:
                window["stops"][side] = "budget"
            else:
                remaining -= hi - lo
                ranges.append((lo, hi))
                window[side] = part
                item["contextWindow"] = window


def fit_response(result):
    """Only optional windows give way when the serialized query response is large."""
    def size(value):
        return len(json.dumps(value, ensure_ascii=False, separators=(",", ":")).encode("utf-8"))

    windows = [(item, item.pop("contextWindow")) for item in result["evidence"] if "contextWindow" in item]
    if not windows:
        return
    remaining = RESPONSE_BYTES - size(result)
    for item, window in windows:
        cost = size({"contextWindow": window}) - 1
        if cost <= remaining:
            item["contextWindow"] = window
            remaining -= cost
