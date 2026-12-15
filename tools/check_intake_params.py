#!/usr/bin/env python3
"""Every intake link must carry parameters the form actually reads.

The defect this exists for: the site carried hundreds of links of the form
/scientific-laser-repair/intake/?brand=raycus, and assets/phasex.js never read
`brand`. Each of those links opened an empty form and the visitor had to retype
the manufacturer. Nothing failed, nothing was logged, and the links looked
correct in the markup - which is exactly why it survived so long.

Two assertions:

  1. parameters   every query key on an intake link is one the form reads, and
                  every ?sector= value is one the sanitizer accepts.
  2. alias        assets/phasex.js still reads `manufacturer` first and falls
                  back to `brand`. The fallback is what keeps the older links
                  working, so losing it would silently reopen the defect.

    python3 tools/check_intake_params.py [--selftest]
"""

from __future__ import annotations

import html
import re
import sys
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

SKIP_PARTS = {".git", "tools", "_handoff", "node_modules"}

# Keys phasex.js reads. `brand` is the compatibility alias for `manufacturer`.
READ_KEYS = {"sector", "manufacturer", "brand", "model", "city", "serial",
             "urgency", "intent", "program"}

# Values analytics.js accepts for sector; anything else is dropped there.
SECTORS = {"industrial", "packaging", "scientific", "company",
           "medical-device", "pharmaceutical"}

INTAKE = re.compile(r'href="([^"]*?/intake/\?[^"]*)"')

# The alias is one statement, and the gate asserts its shape rather than a
# loose set of tokens. phasex.js reads the query keys through a loop, so the
# manufacturer read is q.get(pair[0]); what makes the alias correct is that the
# brand read happens only when that produced nothing. Asserting the whole
# statement is what distinguishes "brand fills a gap" from "brand wins".
ALIAS_STATEMENT = re.compile(
    r"if\(pair\[0\]===['\"]manufacturer['\"]&&!v\)v=q\.get\(['\"]brand['\"]\);")
# patterns are matched against the whitespace-stripped source, so they
# carry no spaces of their own
ALIAS_LOOP = re.compile(r"varv=q\.get\(pair\[0\]\);")


def is_scratch(path: Path) -> bool:
    return path.name.startswith("_")


def publishable(path: Path, root: Path) -> bool:
    return not any(p in SKIP_PARTS for p in path.relative_to(root).parts)


def check_links(root: Path) -> tuple[list[str], int, int]:
    problems: list[str] = []
    links = 0
    pages = 0
    for page in sorted(root.rglob("*.html")):
        if not publishable(page, root) or is_scratch(page):
            continue
        pages += 1
        rel = page.relative_to(root).as_posix()
        text = page.read_text(encoding="utf-8", errors="replace")
        for raw in INTAKE.findall(text):
            links += 1
            query = urlsplit(html.unescape(raw)).query
            for key, values in parse_qs(query, keep_blank_values=True).items():
                if key not in READ_KEYS:
                    problems.append(f"{rel}: ?{key}= is not read by the form "
                                    f"(link: {raw[:70]})")
                if key == "sector":
                    for v in values:
                        if v not in SECTORS:
                            problems.append(f"{rel}: ?sector={v} is not in the "
                                            f"analytics allowlist")
                if not values or values == [""]:
                    problems.append(f"{rel}: ?{key}= has no value")
    return problems, pages, links


def check_alias(root: Path) -> list[str]:
    js = root / "assets" / "phasex.js"
    if not js.is_file():
        return ["assets/phasex.js is missing"]
    return alias_problems(js.read_text(encoding="utf-8"))


def alias_problems(src: str) -> list[str]:
    """Report what is wrong with the alias in this JavaScript, if anything."""
    flat = re.sub(r"/\*.*?\*/", " ", src, flags=re.S)
    flat = re.sub(r"\s+", "", flat)
    out = []
    if not ALIAS_LOOP.search(flat):
        out.append("phasex.js: the query loop no longer reads q.get(pair[0]); "
                   "the alias assertion below cannot be trusted")
    if not ALIAS_STATEMENT.search(flat):
        out.append("phasex.js: brand->manufacturer alias is missing or changed "
                   "shape; an older ?brand= link would reach an empty form")
    if re.search(r"varv=q\.get\(['\"]brand['\"]\)", flat):
        out.append("phasex.js: brand is read first; an explicit ?manufacturer= "
                   "must win over the alias")
    return out


def selftest() -> int:
    bad = 0
    cases = [
        ("known keys pass", "?sector=packaging&manufacturer=Preco", True),
        ("brand alias is accepted", "?brand=raycus", True),
        ("unknown key is caught", "?vendor=preco", False),
        ("bad sector is caught", "?sector=aerospace", False),
        ("empty value is caught", "?manufacturer=", False),
    ]
    for name, query, should_pass in cases:
        ok = True
        for key, values in parse_qs(query.lstrip("?"), keep_blank_values=True).items():
            if key not in READ_KEYS:
                ok = False
            if key == "sector" and any(v not in SECTORS for v in values):
                ok = False
            if not values or values == [""]:
                ok = False
        good = (ok == should_pass)
        print(("PASS  " if good else "MISS  ") + name)
        bad += int(not good)

    root = Path(__file__).resolve().parents[1]
    alias = check_alias(root)
    print(("PASS  " if not alias else "MISS  ") + "phasex.js alias is present and ordered")
    if alias:
        for a in alias:
            print("      ", a)
    bad += int(bool(alias))

    # three mutations of the real statement, each of which must be caught
    good = ("var v=q.get(pair[0]);\n"
            "if(pair[0]==='manufacturer' && !v) v=q.get('brand');")
    mutations = [
        ("alias removed", "var v=q.get(pair[0]);"),
        ("brand read first", "var v=q.get('brand');\n"
                             "if(!v) v=q.get(pair[0]);"),
        ("condition dropped, brand always wins",
         "var v=q.get(pair[0]);\nv=q.get('brand');"),
    ]
    print(("PASS  " if not alias_problems(good) else "MISS  ")
          + "the real statement is accepted")
    bad += int(bool(alias_problems(good)))
    for name, mutant in mutations:
        caught = bool(alias_problems(mutant))
        print(("PASS  " if caught else "MISS  ") + f"mutation caught: {name}")
        bad += int(not caught)

    print(f"\nselftest failures={bad}")
    return 1 if bad else 0


def main() -> int:
    if "--selftest" in sys.argv:
        return selftest()
    root = Path(__file__).resolve().parents[1]
    problems, pages, links = check_links(root)
    problems += check_alias(root)
    print(f"pages={pages} intake_links_with_query={links} findings={len(problems)}")
    for p in problems:
        print(p)
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
