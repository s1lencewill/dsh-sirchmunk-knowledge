"""Small, local-only supplement for explicitly named terms in a query."""
from collections import defaultdict
from dataclasses import dataclass
from pathlib import Path
import re
import time
import unicodedata

from evidence import normalised_text
from markdown_windows import structures

MAX_SECONDS = 3.0
MAX_BYTES = 32 * 1024 * 1024
MAX_WINDOWS = 2
MAX_WINDOW_CHARS = 1200
MAX_ANCHORS = 8
MAX_LINES_PER_FILE = 25_000
_DOI = re.compile(r"\b10\.\d{4,9}/[-._;()/:a-z0-9]+", re.I | re.ASCII)
_FIGURE = r"(?:\bfig(?:ure)?\.?|图)\s*"
_FIGURE_END = r"(?![a-z0-9]|\.[0-9])"
_FIGURE_NUMBER = re.compile(_FIGURE + r"(s?\d{1,3}[a-z]?)" + _FIGURE_END, re.I | re.ASCII)
_FORMULA = re.compile(
    r"(?<![A-Za-z0-9])(?:[A-Z][a-z]?\d{0,3}){1,12}(?:\([IVX]{1,4}\))?(?![A-Za-z0-9])")
_ATOM = re.compile(r"[A-Z][a-z]?")
_ELEMENTS = frozenset(
    "H He Li Be B C N O F Ne Na Mg Al Si P S Cl Ar K Ca Sc Ti V Cr Mn Fe Co Ni Cu Zn "
    "Ga Ge As Se Br Kr Rb Sr Y Zr Nb Mo Tc Ru Rh Pd Ag Cd In Sn Sb Te I Xe Cs Ba La Ce Pr "
    "Nd Pm Sm Eu Gd Tb Dy Ho Er Tm Yb Lu Hf Ta W Re Os Ir Pt Au Hg Tl Pb Bi Po At Rn Fr Ra "
    "Ac Th Pa U Np Pu Am Cm Bk Cf Es Fm Md No Lr Rf Db Sg Bh Hs Mt Ds Rg Cn Nh Fl Mc Lv Ts Og".split()
)
_QUOTED = re.compile(r'["“「](.{2,80}?)["”」]')
_SHORT_CJK = re.compile(r"[\u3400-\u4dbf\u4e00-\u9fff]{2,8}")
_REFERENCES = re.compile(
    r"^\s*(?:[■◆]\s*)?(?:#{1,6}\s+)?(?:references|bibliography|literature cited|参考文献|参考资料)\s*$",
    re.I,
)
_PAGE = re.compile(r"^\s*PDF\s+page\s+\d+\s*$", re.I)
_BODY = {"body", "unknown"}


@dataclass(frozen=True)
class Anchor:
    kind: str
    label: str
    pattern: re.Pattern


@dataclass(frozen=True)
class Window:
    file: str
    start: int
    excerpt: str
    rank: tuple
    anchors: frozenset


def anchors(query):
    text = unicodedata.normalize("NFKC", query or "")
    found = {}

    def add(kind, term, expression, flags=0):
        if len(found) < MAX_ANCHORS and term:
            found.setdefault((kind, term), Anchor(kind, term, re.compile(expression, flags)))

    for match in _DOI.finditer(text):
        term = match[0].rstrip(".,;:").casefold()
        while term.endswith(")") and term.count(")") > term.count("("):
            term = term[:-1]
        add("doi", term, r"(?<![a-z0-9.])" + re.escape(term) + r"(?![a-z0-9_/:-]|\.[a-z0-9])", re.I)
    for match in _FIGURE_NUMBER.finditer(text):
        term = match[1].casefold()
        add("figure", term, _FIGURE + re.escape(term) + _FIGURE_END, re.I | re.ASCII)
    # A DOI or figure panel number is already an anchor. Do not re-interpret it as a formula.
    formula_text = _FIGURE_NUMBER.sub(" ", _DOI.sub(" ", text))
    for match in _FORMULA.finditer(formula_text):
        term = match[0]
        atoms = _ATOM.findall(term.split("(")[0])
        if (any(c.isdigit() for c in term) or "(" in term) and all(atom in _ELEMENTS for atom in atoms):
            add("formula", term, r"(?<![A-Za-z0-9])" + re.escape(term) + r"(?![A-Za-z0-9])")
    phrases = [match[1].strip() for match in _QUOTED.finditer(text)]
    short = text.strip(" \t\r\n？?。！!")
    if _SHORT_CJK.fullmatch(short):
        phrases.append(short)
    for term in phrases:
        expression = re.escape(term)
        if term and term[0].isascii() and term[0].isalnum():
            expression = r"(?<![a-z0-9])" + expression
        if term and term[-1].isascii() and term[-1].isalnum():
            expression += r"(?![a-z0-9])"
        if len(term) >= 2:
            add("phrase", term.casefold(), expression, re.I)
    return tuple(found.values())


def _windows(path, text, found, terms, stop):
    lines = text.split("\n")
    kinds = structures(lines)
    offset = 0
    in_references = False
    for index, line in enumerate(lines):
        if index % 128 == 0 and stop():
            return
        start = offset
        offset += len(line) + 1
        if _REFERENCES.match(line):
            in_references = True
            continue
        if in_references and kinds[index] == "metadata" and line.lstrip().startswith("#"):
            in_references = False
        if in_references or kinds[index] in {"references", "code"} or _PAGE.match(line):
            continue
        if not line.strip() or len(line) > MAX_WINDOW_CHARS:
            continue
        normalized = unicodedata.normalize("NFKC", line)
        matches = [anchor for anchor in found if anchor.pattern.search(normalized)
                   and (kinds[index] in _BODY or anchor.kind == "doi")]
        if not matches:
            continue
        # Keep one continuation on either side of a body match, within its paragraph and page.
        first, last = index, index + 1
        if kinds[index] in _BODY:
            if (index > 0 and kinds[index - 1] in _BODY and lines[index - 1].strip()
                    and not _PAGE.match(lines[index - 1]) and not _REFERENCES.match(lines[index - 1])):
                first -= 1
                start -= len(lines[first]) + 1
            if (last < len(lines) and kinds[last] in _BODY and lines[last].strip()
                    and not _PAGE.match(lines[last]) and not _REFERENCES.match(lines[last])):
                last += 1
        block = "\n".join(lines[first:last])
        if len(block) > MAX_WINDOW_CHARS:
            block, start = line, offset - len(line) - 1
        start += len(block) - len(block.lstrip())
        excerpt = block.strip()
        folded = unicodedata.normalize("NFKC", excerpt).casefold()
        score = sum(term in folded for term in terms)
        # Figure labels at the beginning of a line are preferred for figure requests.
        caption = bool(any(a.kind == "figure" for a in matches) and _FIGURE_NUMBER.match(normalized.lstrip()))
        yield Window(path, start, excerpt, (len(matches), caption, score, -index),
                     frozenset((a.kind, a.label) for a in matches))


def find_windows(manifest, query, terms, evidence, *, max_per_file, can_search=None):
    """Rank bounded windows from snapshot bytes. The caller re-verifies every result."""
    found = anchors(query)
    if not found:
        return (), False
    limit = time.monotonic() + MAX_SECONDS
    spent = 0
    by_file = {}
    figure_files = defaultdict(set)
    covered = defaultdict(list)
    represented = set()
    for item in evidence:
        covered[item["relativePath"]].append((item["startChar"], item["endChar"]))
        normalized = unicodedata.normalize("NFKC", item["excerpt"])
        represented.update((a.kind, a.label) for a in found if a.pattern.search(normalized))

    def stop():
        return time.monotonic() >= limit or (can_search is not None and not can_search())

    complete = True
    for path, entry in sorted(manifest.items(), key=lambda pair: pair[1]["relativePath"]):
        if stop():
            complete = False
            break
        remaining_bytes = MAX_BYTES - spent
        expected_bytes = entry.get("bytes", remaining_bytes)
        if expected_bytes > remaining_bytes:
            complete = False
            continue
        try:
            with Path(path).open("rb") as stream:
                data = stream.read(expected_bytes + 1)
            spent += len(data)
            if len(data) > expected_bytes:
                complete = False
                if spent >= MAX_BYTES:
                    break
                continue
            text = normalised_text(data)
        except (OSError, UnicodeError):
            complete = False
            continue
        normalized = unicodedata.normalize("NFKC", text)
        folded = normalized.casefold()
        present = tuple(anchor for anchor in found
                        if (anchor.kind == "figure" and ("fig" in folded or "图" in folded)
                            or anchor.kind == "formula" and anchor.label in normalized
                            or anchor.kind in {"phrase", "doi"} and anchor.label in folded)
                        and anchor.pattern.search(normalized))
        if not present:
            continue
        for a in present:
            if a.kind == "figure":
                figure_files[a.label].add(path)
        if text.count("\n") >= MAX_LINES_PER_FILE:
            complete = False
            continue
        existing = covered[entry["relativePath"]]
        if len(existing) >= max_per_file:
            continue
        best = {}
        for window in _windows(path, text, present, terms, stop):
            end = window.start + len(window.excerpt)
            if any(first < end and window.start < last for first, last in existing):
                continue
            key = window.anchors
            if key not in best or window.rank > best[key].rank:
                best[key] = window
        if stop():
            complete = False
            break
        if best:
            by_file[path] = best.values()

    # A bare figure number can recur across the library. Offer it only when the
    # scan established a unique document, or a specific term anchors the excerpt.
    eligible = [window for windows in by_file.values() for window in windows
                if any(kind != "figure" or (complete and len(figure_files[label]) == 1)
                       for kind, label in window.anchors)]
    chosen = []
    for _ in range(MAX_WINDOWS):
        if not eligible:
            break
        best = max(eligible, key=lambda window: (
            len(window.anchors - represented), window.rank, window.file))
        chosen.append(best)
        represented.update(best.anchors)
        eligible = [window for window in eligible if window.file != best.file]
    return tuple(chosen), not complete
