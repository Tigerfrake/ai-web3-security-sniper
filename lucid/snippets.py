"""Pull REAL code snippets out of the source for a finding's `location`.

The model writes locations like "vault/V4Vault.sol:922-924 and 1445-1490" or
"SecondSwap_Marketplace.sol:_handleTransfers (lines 478-492)". This module turns
that text into the actual lines from the files on disk, so a report can show the
vulnerable code without trusting the model to quote it. If the model cited the
wrong lines, the snippet shows what is really at those lines - the mistake is
visible instead of hidden.

It understands: line ranges (12-30), single lines (12 or L12), and function
names (the whole function body is found by matching braces). A name only counts
if a function/modifier of that name exists in the file, so prose in a location
string is ignored.
"""

import re
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

_FILE_RE = re.compile(r"[A-Za-z0-9_./\-]+\.sol")
_RANGE_RE = re.compile(r"(?<![\w.])L?(\d{1,6})\s*[-\u2013\u2014]\s*L?(\d{1,6})(?![\w.])")
_SINGLE_RE = re.compile(r"(?<![\w.])L?(\d{1,6})(?![\w.])")
_IDENT_RE = re.compile(r"[A-Za-z_]\w*")


@dataclass
class Snippet:
    path: str  # relative to the scanned folder
    start: int
    end: int
    code: str  # lines with their original line numbers
    truncated: bool = False


@lru_cache(maxsize=8)
def _sol_files(root: str) -> tuple[str, ...]:
    r = Path(root)
    return tuple(sorted(p.relative_to(r).as_posix() for p in r.rglob("*.sol")))


def resolve_file(root: Path, name: str) -> str | None:
    """Map a file name from a finding to a path relative to `root`.

    'V4Vault.sol', 'vault/V4Vault.sol' and 'src/vault/V4Vault.sol' all resolve to
    the same file when it exists under `root`. Leading directories the model
    added beyond what exists under `root` are dropped one at a time.
    """
    files = _sol_files(str(Path(root)))
    parts = [p for p in name.strip().replace("\\", "/").split("/") if p and p != "."]
    for i in range(len(parts)):
        suffix = "/".join(parts[i:])
        matches = [f for f in files if f == suffix or f.endswith("/" + suffix)]
        if matches:
            return min(matches, key=len)
    return None


def parse_location(location: str) -> list[tuple[str, str]]:
    """Split a location string into (file name, the text that follows it) pairs."""
    matches = list(_FILE_RE.finditer(location))
    out = []
    for k, m in enumerate(matches):
        end = matches[k + 1].start() if k + 1 < len(matches) else len(location)
        out.append((m.group(0), location[m.end():end]))
    return out


def resolve_files(location: str, root: Path) -> list[str]:
    """Unique files (relative to `root`) that a location refers to, in order."""
    seen: list[str] = []
    for fname, _ in parse_location(location):
        rel = resolve_file(root, fname)
        if rel and rel not in seen:
            seen.append(rel)
    return seen


def _block_end(lines: list[str], i: int) -> int:
    """Index of the line where the block starting at line i closes."""
    depth = 0
    opened = False
    for j in range(i, len(lines)):
        for ch in lines[j].split("//")[0]:
            if ch == "{":
                depth += 1
                opened = True
            elif ch == "}":
                depth -= 1
                if opened and depth == 0:
                    return j
            elif ch == ";" and not opened and depth == 0:
                return j  # declaration without a body (interface)
    return min(i + 40, len(lines) - 1)


def _function_spans(lines: list[str], name: str) -> list[tuple[int, int]]:
    """1-based inclusive (start, end) of each function/modifier called `name`."""
    if name == "constructor":
        pat = re.compile(r"\bconstructor\s*\(")
    else:
        pat = re.compile(rf"\b(?:function|modifier)\s+{re.escape(name)}\s*\(")
    spans = []
    for i, line in enumerate(lines):
        if pat.search(line):
            spans.append((i + 1, _block_end(lines, i) + 1))
    return spans[:2]


def extract_snippets(
    location: str,
    root: Path,
    context: int = 2,
    max_lines: int = 60,
    max_snippets: int = 6,
) -> list[Snippet]:
    """Real source lines for everything a location string points at."""
    root = Path(root)
    snippets: list[Snippet] = []
    for fname, spec in parse_location(location):
        rel = resolve_file(root, fname)
        if rel is None:
            continue
        lines = (root / rel).read_text(encoding="utf-8", errors="replace").splitlines()
        n = len(lines)

        spans: list[tuple[int, int]] = []
        for m in _RANGE_RE.finditer(spec):
            a, b = sorted((int(m.group(1)), int(m.group(2))))
            spans.append((max(1, a - context), min(n, b + context)))
        rest = _RANGE_RE.sub(" ", spec)
        for m in _SINGLE_RE.finditer(rest):
            a = int(m.group(1))
            if 1 <= a <= n:
                spans.append((max(1, a - context), min(n, a + context)))
        for name in dict.fromkeys(_IDENT_RE.findall(rest)):
            spans.extend(_function_spans(lines, name))

        spans = [(a, b) for a, b in spans if a <= n and b >= a]
        spans.sort()
        merged: list[list[int]] = []
        for a, b in spans:
            if merged and a <= merged[-1][1] + 1:
                merged[-1][1] = max(merged[-1][1], b)
            else:
                merged.append([a, b])

        for a, b in merged:
            truncated = False
            if b - a + 1 > max_lines:
                b, truncated = a + max_lines - 1, True
            code = "\n".join(f"{i:>5}  {lines[i - 1]}" for i in range(a, b + 1))
            if truncated:
                code += "\n" + " " * 7 + "..."
            snippets.append(Snippet(rel, a, b, code, truncated))
            if len(snippets) >= max_snippets:
                return snippets
    return snippets