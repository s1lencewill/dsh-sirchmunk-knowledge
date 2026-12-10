"""Find measured dependence in an already retrieved document. Never derive a scientific claim."""
from dataclasses import dataclass
import re
import unicodedata

from exact_lookup import anchors
from markdown_windows import structures


def pattern(expr):
    return re.compile(expr, re.I)


FACTORS = tuple(map(pattern, (
    r"(?<![a-z])pH(?![a-z])|酸碱度",
    r"\btemperature\b|温度",
    r"\bionic strength\b|离子强度",
)))
# A product such as sulfate cannot stand in for a reactant such as sulfite.
SPECIES = tuple(map(pattern, (
    r"臭氧|\bozone\b|\bO\s*3\b",
    r"二氧化硫|四价硫|亚硫酸|sul(?:f|ph)ur dioxide|\b(?:s|sulfur)\s*\(\s*IV\s*\)|\b(?:bi)?sul(?:f|ph)ites?\b|\bSO2\b|\bH?SO3\b",
    r"过氧化氢|双氧水|hydrogen peroxide|\bH2O2\b",
    r"二氧化氮|nitrogen dioxide|\bNO2\b",
)))
VARIATION = pattern(r"依赖|影响|效应|变化|是否|如何|随|depend|affect|influence|effect|vary|varies|change|versus")
CONTROL = pattern(r"self[-\s]*(?:decompo|decay)|自(?:身|发)?分解|空白(?:对照|实验)|\b(?:blank|control) (?:experiment|sample|run)s?\b")
KINETIC = pattern(r"\brates?\b|\bkinetic|\breaction orders?\b|\bsecond[- ]order\b|速率|动力学|反应级数")
RATE_QUANTITY = pattern(r"\brate constants?\b|\breaction rates?\b|\b(?:first|second)[- ]order (?:rate|dependence)|速率常数|反应速率")
REACTION_QUERY = pattern(r"氧化|还原|反应|生成|动力学|速率|水解|oxidation|reduction|hydrolysis|\breact\w*|\brate|\bkinetic")
MEASURED = pattern(r"\b(?:measur\w*|data|observ\w*|experiment\w*|plotted|fit(?:ted)?|figure|fig\.)\b|测量|实测|实验|图\s*\d")
DEPENDENCE = pattern(r"(?:as a function of|depend\w*\s+(?:on|of)|(?:increas|decreas|vari)\w* (?:with|as)|"
                     r"plotted (?:against|versus)|independent of|no (?:measurable )?effect of)\s*$")
FOLLOWING = pattern(r"^\s*(?:[- ]dependen|\w{0,4}\s*dependence\b|的(?:变化|影响|依赖)|升高|降低|增加|变化)")
CONDITION = pattern(r"\d\s*(?:[°ºø]\s*[CF]|kelvin\b|K\b|mol\b|mM\b|M\b)|constant ionic strength|恒定离子强度")
BOUNDARY = pattern(r"^\s*(?:PDF page \d+|references|bibliography|literature cited|参考文献)\s*$")
MAX_LINES = 25_000
MAX_CHARS = 2_000_000
WINDOW_CHARS = 750


def folded(text):
    return unicodedata.normalize("NFKC", text)


@dataclass(frozen=True)
class Dependence:
    factor: re.Pattern
    subjects: tuple


def focus(query):
    query = folded(query or "")
    factors = [factor for factor in FACTORS if factor.search(query)]
    if len(factors) != 1 or not VARIATION.search(query) or not REACTION_QUERY.search(query) or CONTROL.search(query):
        return None
    subjects = [subject for subject in SPECIES if subject.search(query)]
    for term in anchors(query):
        if term.kind == "formula" and not any(p.search(term.label) for p in subjects):
            subjects.append(term.pattern)
    return Dependence(factors[0], tuple(subjects)) if subjects else None


def control_only(excerpt, intent):
    """Keep a mixed excerpt when a separate sentence reports the queried reaction's measurement."""
    text = folded(excerpt)
    if not CONTROL.search(text):
        return False
    sentences = re.split(r"(?<=[.!?。])\s+", text)
    return not any(not CONTROL.search(s) and intent.factor.search(s) and KINETIC.search(s)
                   and all(subject.search(s) for subject in intent.subjects) for s in sentences)


def windows(text, intent, limit, can_search=None):
    """Rank locally, cut only at original offsets. A header can supply context, never evidence alone."""
    if not intent or len(text) > MAX_CHARS or text.count("\n") >= MAX_LINES:
        return []
    lines = text.split("\n")
    kinds = structures(lines)
    starts, eligible, pos = [], [], 0
    references = False
    for index, line in enumerate(lines):
        starts.append(pos)
        pos += len(line) + 1
        if BOUNDARY.fullmatch(line) and not line.lstrip().lower().startswith("pdf page"):
            references = True
        if line.startswith("#") and kinds[index] == "metadata":
            references = False
        eligible.append(not references and kinds[index] in {"body", "unknown"} and
                        bool(line.strip()) and len(line) <= WINDOW_CHARS and not BOUNDARY.fullmatch(line))
    opening = folded(" ".join(line for i, line in enumerate(lines[:12]) if eligible[i]))[:1400]
    topical = all(p.search(opening) for p in intent.subjects)
    candidates = []
    for i, line in enumerate(lines):
        if i % 128 == 0 and can_search and not can_search():
            return []
        if not eligible[i] or not intent.factor.search(folded(line)):
            continue
        left = right = i
        while left > max(0, i - 3) and eligible[left-1]:
            left -= 1
        while right + 1 < min(len(lines), i + 4) and eligible[right+1]:
            right += 1
        # Centre the relationship on this occurrence, not on a different variable in the paragraph.
        prefix = folded(lines[i-1] + " ") if left < i else ""
        center = prefix + folded(line)
        following = " " + folded(lines[i+1]) if right > i else ""
        related = any(DEPENDENCE.search(center[:m.start()]) or FOLLOWING.search((center + following)[m.end():])
                      or re.search(r"随\s*$", center[:m.start()])
                      for m in intent.factor.finditer(center, len(prefix)))
        if not related:
            continue
        while starts[right] + len(lines[right]) - starts[left] > WINDOW_CHARS:
            if i - left > right - i:
                left += 1
            else:
                right -= 1
        start = starts[left]
        block = text[start:starts[right] + len(lines[right])]
        comparison = folded(block)
        near = folded(" ".join(lines[max(left, i-2):min(right, i+2)+1]))
        if CONTROL.search(comparison) or not KINETIC.search(near):
            continue
        matched = sum(bool(p.search(comparison)) for p in intent.subjects)
        if not matched or (matched < len(intent.subjects) and not topical):
            continue
        if matched < len(intent.subjects) and any(p.search(near) for p in SPECIES if p not in intent.subjects):
            continue
        rank = (bool(RATE_QUANTITY.search(near)), bool(MEASURED.search(comparison)),
                bool(CONDITION.search(comparison)), matched, -i)
        candidates.append((rank, start, block))
    selected = []
    for _, start, block in sorted(candidates, reverse=True):
        if any(start < prev + len(s) and prev < start + len(block) for prev, s in selected):
            continue
        selected.append((start, block))
        if len(selected) == limit:
            break
    return selected
