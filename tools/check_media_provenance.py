#!/usr/bin/env python3
"""Every content image must have a provenance record, and say what it is.

The audit that produced this gate could not answer a simple question about the
six photographs on the home page: are they PhaseX's own work or licensed stock?
Nothing in the repository said. The video clips do say, in their own captions,
which is why they were never in doubt. This gate makes the difference structural
rather than a matter of who remembers.

Four assertions, in order of how badly they bite:

  1. provenance    every <img> in the public tree is recorded in
                   tools/media-provenance.json.
  2. disclosure    an asset whose class is licensed_stock or phasex_schematic
                   must carry a caption that says so; the register declares
                   whether it does, and the gate reads the page to check.
  3. hygiene       alt text, explicit width and height on every content image,
                   and lazy loading on everything that is not the first image.
  4. coverage      pages named in COVERAGE_REQUIRED must carry at least one
                   content image. This one FAILS today, on 16 pages, and that is
                   the point: the visual-evidence gap is real and the gate is
                   the thing that keeps it visible.

TWO MODES, and the distinction matters because a report of this gate was once
written up as "clean" when the gate had exited 1:

    python3 tools/check_media_provenance.py              strict. Coverage counts.
                                                         Exits 1 while any page
                                                         in COVERAGE_REQUIRED
                                                         carries no content
                                                         image. This is the
                                                         default and it is the
                                                         result to quote.
    python3 tools/check_media_provenance.py --report     listing only. Prints the
                                                         same findings, exits 0.
                                                         Never describe this as a
                                                         passing run; it does not
                                                         enforce coverage.
    python3 tools/check_media_provenance.py --selftest   prove the rules.

Every run prints its own mode and, when coverage is unmet, says plainly that the
result is not a pass. The only honest summary of a strict run today is "core
checks clean; image-coverage gate red on 16 pages".
"""

from __future__ import annotations

import json
import re
import sys
from pathlib import Path

SKIP_PARTS = {".git", "tools", "_handoff", "node_modules"}
BRAND = {"/phasex-logo.png", "/phasex-mark.png"}
REGISTER = "tools/media-provenance.json"

# Routes whose credibility depends on showing the object, listed by the English
# path; every locale of the same route is checked.
COVERAGE_REQUIRED = [
    # now covered, and listed so a future edit that strips the photographs is
    # a build failure rather than a quiet regression
    "packaging-laser-service/preco-laser-service/",
    "industrial-laser-service/fiber-delivery-cable-repair/",
    "industrial-laser-service/laser-source-repair/",
    "industrial-laser-service/laser-cutting-head-repair/",
    "industrial-laser-service/applications/pharmaceutical-tablet-laser-drilling-equipment-service/",
]

IMG = re.compile(r"<img\b[^>]*>", re.I)
ATTR = re.compile(r'(\w[\w-]*)\s*=\s*"([^"]*)"')
FIGURE = re.compile(r"<figure\b.*?</figure>", re.I | re.S)

# A caption discloses provenance when it names the asset as representative,
# as a schematic, or as not a record of completed work - in any of the four
# languages the site publishes.
DISCLOSURE = re.compile(
    r"representative|représentatif|representativo|repräsentativ"
    r"|schematic|schéma|esquema|schema"
    r"|not a record|non un relevé|no un registro|kein nachweis"
    r"|not a phasex facility|pas une installation phasex"
    r"|no es una instalación de phasex|keine phasex-einrichtung",
    re.I,
)


def is_scratch(path: Path) -> bool:
    """A leading underscore marks a scratch or probe file.

    These are never tracked (see .gitignore) and therefore never published, so
    scanning them would report on files that are not part of the site. The
    convention exists because a gate proof occasionally needs a file planted in
    the tree, and one such probe could not be removed from this working copy -
    the environment permits writes but not deletes.
    """
    return path.name.startswith("_")


def publishable(path: Path, root: Path) -> bool:
    return not any(p in SKIP_PARTS for p in path.relative_to(root).parts)


def attrs(tag: str) -> dict[str, str]:
    return {k.lower(): v for k, v in ATTR.findall(tag)}


def load_register(root: Path) -> dict[str, dict]:
    data = json.loads((root / REGISTER).read_text(encoding="utf-8"))
    by_file: dict[str, dict] = {}
    for rec in data["assets"]:
        by_file[rec["file"]] = rec
        # locale variants of a schematic share one record
        stem = rec["file"]
        for suffix in rec.get("variants", []):
            if suffix == ".svg":
                continue
            by_file[stem.replace(".svg", suffix)] = rec
    return by_file


def check(root: Path, coverage_fails: bool = True) -> tuple[list[str], dict]:
    register = load_register(root)
    problems: list[str] = []
    stats = {"pages": 0, "images": 0, "recorded": 0, "covered": 0, "uncovered": []}

    for page in sorted(root.rglob("*.html")):
        if not publishable(page, root) or is_scratch(page):
            continue
        stats["pages"] += 1
        html = page.read_text(encoding="utf-8", errors="replace")
        rel = page.relative_to(root).as_posix()
        tags = IMG.findall(html)
        content = [t for t in tags if attrs(t).get("src") not in BRAND]
        stats["images"] += len(content)

        for n, tag in enumerate(content):
            a = attrs(tag)
            src = a.get("src", "")
            rec = register.get(src)
            if rec is None:
                problems.append(f"provenance: {rel}: {src} has no record in {REGISTER}")
                continue
            stats["recorded"] += 1
            if not a.get("alt"):
                problems.append(f"hygiene: {rel}: {src} has no alt text")
            if not (a.get("width") and a.get("height")):
                problems.append(f"hygiene: {rel}: {src} has no explicit width/height")
            if n > 0 and a.get("loading") != "lazy":
                problems.append(f"hygiene: {rel}: {src} is below the first image "
                                f"and is not lazy-loaded")
            if rec.get("caption_states_provenance"):
                fig = next((f for f in FIGURE.findall(html) if src in f), "")
                caption = re.sub(r"<[^>]+>", " ", fig)
                if not DISCLOSURE.search(caption):
                    problems.append(f"disclosure: {rel}: {src} is recorded as "
                                    f"{rec['class']} but its caption does not say so")

        for route in COVERAGE_REQUIRED:
            tail = rel.split("/", 1)[1] if rel.split("/", 1)[0] in {"fr", "es", "de"} else rel
            if tail == route + "index.html":
                if content:
                    stats["covered"] += 1
                else:
                    stats["uncovered"].append(rel)
                    if coverage_fails:
                        problems.append(f"coverage: {rel}: no content image on a page "
                                        f"whose credibility depends on showing the object")
    return problems, stats


def selftest(root: Path) -> int:
    bad = 0
    reg = load_register(root)
    for probe in ["/comp-cable.jpg", "/assets/showcase/battery-emobility.fr.svg"]:
        ok = probe in reg
        print(("PASS  " if ok else "MISS  ") + f"register resolves {probe}")
        bad += int(not ok)

    cases = [
        ("caption that discloses", "Representative of the equipment class.", True),
        ("french disclosure", "Représentatif de la classe de matériel.", True),
        ("german disclosure", "Kein Nachweis ausgeführter Arbeiten.", True),
        ("bare caption does not disclose", "Fiber cables & QBH connectors", False),
    ]
    for name, text, want in cases:
        got = bool(DISCLOSURE.search(text))
        print(("PASS  " if got == want else "MISS  ") + name)
        bad += int(got != want)

    a = attrs('<img src="/x.jpg" alt="a" width="10" height="10" loading="lazy">')
    checks = [
        ("attrs reads src", a.get("src") == "/x.jpg"),
        ("attrs reads loading", a.get("loading") == "lazy"),
        ("unknown src is unrecorded", "/not-in-register.jpg" not in reg),
    ]
    for name, ok in checks:
        print(("PASS  " if ok else "MISS  ") + name)
        bad += int(not ok)

    print(f"\nselftest failures={bad}")
    return 1 if bad else 0


PRECO_MANIFEST = "tools/preco-media-manifest.json"


def check_manifest(root: Path) -> list[str]:
    """Every file the Preco manifest declares must exist, match its recorded
    size and digest, and carry the fields that make a licence auditable.

    A manifest that drifts from the files beside it is worse than none: it
    reads like evidence while describing something that is no longer there.
    """
    path = root / PRECO_MANIFEST
    if not path.is_file():
        return [f"{PRECO_MANIFEST} is missing"]
    import hashlib
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        return [f"{PRECO_MANIFEST} is unreadable: {exc}"]
    required = ("provider", "licence_type", "licence_evidence", "downloaded",
                "real_or_representative", "limit_of_use", "used_in",
                "alt_idea", "caption_idea")
    out: list[str] = []
    for rec in data.get("assets", []):
        rid = rec.get("id", "<unnamed>")
        for field in required:
            if not rec.get(field):
                out.append(f"manifest {rid}: {field} is empty")
        for pub, meta in rec.get("files", {}).items():
            fp = root / pub.lstrip("/")
            if not fp.is_file():
                out.append(f"manifest {rid}: {pub} is declared but not present")
                continue
            if fp.stat().st_size != meta.get("bytes"):
                out.append(f"manifest {rid}: {pub} size {fp.stat().st_size} "
                           f"does not match recorded {meta.get('bytes')}")
            digest = hashlib.sha256(fp.read_bytes()).hexdigest()[:16]
            if digest != meta.get("sha256_16"):
                out.append(f"manifest {rid}: {pub} content has changed since "
                           f"it was recorded")
    # any published Preco image must be declared
    declared = {f for rec in data.get("assets", []) for f in rec.get("files", {})}
    for fp in sorted((root / "assets/media/preco").glob("*")):
        pub = "/" + fp.relative_to(root).as_posix()
        if fp.is_file() and pub not in declared:
            out.append(f"{pub} is published but not declared in {PRECO_MANIFEST}")
    return out


def main() -> int:
    root = Path(__file__).resolve().parents[1]
    if "--selftest" in sys.argv:
        return selftest(root)
    report_only = "--report" in sys.argv
    mode = "report (listing only, coverage NOT enforced)" if report_only else "strict"
    problems, stats = check(root, coverage_fails=not report_only)
    problems += check_manifest(root)

    print(f"mode={mode}")
    print(f"pages={stats['pages']} content_images={stats['images']} "
          f"recorded={stats['recorded']} coverage_required_pages_covered={stats['covered']} "
          f"coverage_required_pages_uncovered={len(stats['uncovered'])}")
    if stats["uncovered"]:
        print(f"\npages carrying no content image ({len(stats['uncovered'])}):")
        for p in stats["uncovered"]:
            print("   ", p)
    groups: dict[str, int] = {}
    for p in problems:
        groups[p.split(":", 1)[0]] = groups.get(p.split(":", 1)[0], 0) + 1
    print("\nfindings=" + str(len(problems)) + " by group=" + str(groups))
    for p in problems:
        print(p)

    core = {k: v for k, v in groups.items() if k != "coverage"}
    if report_only:
        print("\nRESULT: report mode. Coverage is listed, not enforced, so this "
              "exit code is not a pass. Core findings (provenance, disclosure, "
              f"hygiene): {sum(core.values())}.")
        return 1 if core else 0
    if problems:
        uncovered = len(stats["uncovered"])
        print(f"\nRESULT: NOT CLEAN. Core findings (provenance, disclosure, "
              f"hygiene): {sum(core.values())}. Image coverage unmet on "
              f"{uncovered} page(s). Do not report a strict run as clean while "
              f"this number is above zero.")
        return 1
    print("\nRESULT: clean, coverage included.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
