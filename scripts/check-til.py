#!/usr/bin/env python3
"""Check TIL notes and post tags before a build.

Rules (see AGENTS.md, "TIL"):

- Each note is content/til/<unix-ts>.md with TOML front matter.
- `date` is a UTC datetime (ends in Z) equal to the filename timestamp.
  The week pages are built from the filename, the note page from `date`;
  if they differ, the note drops out of its week and the feed.
- `title` is set; only known keys are used.
- A link note's [source] table has an author and an http(s) url with a host
  (the domain comes from it), and, optionally, a one-line title (the
  source's title) and a one-line context. The body is free Markdown; quoted
  words go in > blockquotes. The old [quote] table is rejected: it was
  renamed to [source] when quote notes became link notes.
- Every note has a type (data/note-types.toml). A link note ([source]) is
  "link" and needs no `kind`; any other note must set `kind` to a known
  type other than "link". `kind = "link"` without [source] is rejected, and
  so is a link note with another `kind`. (The key is `kind`, not `type`:
  Hugo reserves `type` to pick a layout.)
- Every tag, on notes and on Writing posts, is in data/tags.json, and no
  item carries a tag next to its own parent (the tag page rolls children up).
- Every series has a content/series/<slug>/_index.md.

Run by the deploy workflow and the pre-commit hook. Exit 0 if clean, 1 with
one line per problem otherwise.

Usage:
    python3 scripts/check-til.py
"""

import json
import re
import sys
import tomllib
from datetime import datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
NOTES = ROOT / "content/til"
BLOG = ROOT / "content/blog"
NOTE_KEYS = {"title", "date", "tags", "series", "mastodon", "anchor", "aliases", "source", "kind"}
SOURCE_KEYS = {"url", "author", "title", "context"}
SERIES = ROOT / "content/series"
NOTE_TYPES = ROOT / "data/note-types.toml"


def tag_problems(fm: dict, vocab: dict) -> list[str]:
    """Unknown tags, a tag next to its own ancestor, unknown series."""
    tags = fm.get("tags", [])
    errors = []
    if bad := [t for t in tags if t not in vocab]:
        errors.append(f"tags not in data/tags.json: {bad}")
    for t in tags:
        parent = vocab.get(t, {}).get("parent")
        while parent:
            if parent in tags:
                errors.append(f"drop {parent!r}: {t!r} already rolls up to it")
            parent = vocab.get(parent, {}).get("parent")
    if bad := [s for s in fm.get("series", []) if not (SERIES / s / "_index.md").exists()]:
        errors.append(f"series without content/series/<slug>/_index.md: {bad}")
    return errors


def front_matter(path: Path) -> dict:
    text = path.read_text(encoding="utf-8")
    m = re.match(r"\+\+\+\n(.*?)\n\+\+\+\n", text, re.S)
    if not m:
        raise ValueError("no TOML front matter (+++)")
    return tomllib.loads(m.group(1))


def check_note(path: Path, vocab: set[str]) -> list[str]:
    fm = front_matter(path)
    errors = []
    if not isinstance(fm.get("title"), str) or not fm["title"].strip():
        errors.append("missing title")
    date = fm.get("date")
    if not isinstance(date, datetime) or date.utcoffset() != timedelta(0):
        errors.append(f"date must be a UTC datetime like 2026-10-19T12:00:00Z, got {date!r}")
    elif int(date.timestamp()) != int(path.stem):
        errors.append(f"date {date:%Y-%m-%dT%H:%M:%SZ} doesn't match the filename "
                      f"(expected {datetime.fromtimestamp(int(path.stem), timezone.utc):%Y-%m-%dT%H:%M:%SZ})")
    kinds = {t["id"] for t in tomllib.loads(NOTE_TYPES.read_text(encoding="utf-8"))["types"]}
    kind = fm.get("kind")
    if "type" in fm:
        errors.append("use `kind`, not `type` (Hugo reserves `type` for layouts)")
    elif "source" in fm:
        if kind not in (None, "link"):
            errors.append(f"a link note ([source]) is always kind \"link\"; drop kind = {kind!r}")
    elif kind is None:
        errors.append(f"missing kind: one of {sorted(kinds - {'link'})} (data/note-types.toml)")
    elif kind == "link":
        errors.append('kind = "link" needs a [source] table')
    elif kind not in kinds:
        errors.append(f"unknown kind {kind!r}: use one of {sorted(kinds - {'link'})} (data/note-types.toml)")
    if "quote" in fm:
        errors.append("[quote] is now [source] (same author, url, context); "
                      "put the quoted words in > blockquotes in the body")
    if unknown := set(fm) - NOTE_KEYS - {"quote", "type"}:
        errors.append(f"unknown keys: {sorted(unknown)}")
    if "source" in fm:
        s = fm["source"]
        if not isinstance(s, dict):
            errors.append("source must be a table: [source] with url, author, title, context")
        else:
            if unknown := set(s) - SOURCE_KEYS:
                errors.append(f"unknown [source] keys: {sorted(unknown)}")
            if not isinstance(s.get("author"), str) or not s["author"].strip():
                errors.append("[source] needs an author")
            if not re.match(r"https?://[^/\s?#]+", str(s.get("url", ""))):
                errors.append("[source] needs a url to the exact source (http or https, with a host)")
            for key in ("title", "context"):
                if key in s and (not isinstance(s[key], str) or not s[key].strip() or "\n" in s[key]):
                    errors.append(f"[source] {key} must be one non-empty line")
    errors += tag_problems(fm, vocab)
    return errors


def main() -> int:
    vocab = json.loads((ROOT / "data/tags.json").read_text(encoding="utf-8"))
    problems = [f"data/tags.json: {t}: unknown parent {v['parent']!r}"
                for t, v in vocab.items() if v.get("parent") and v["parent"] not in vocab]
    for path in sorted(NOTES.glob("*.md")):
        if path.name == "_index.md":
            continue
        if not re.fullmatch(r"\d{10}", path.stem):
            problems.append(f"{path.relative_to(ROOT)}: name must be <unix-ts>.md")
            continue
        try:
            errors = check_note(path, vocab)
        except (ValueError, tomllib.TOMLDecodeError) as e:
            errors = [str(e)]
        problems += [f"{path.relative_to(ROOT)}: {e}" for e in errors]
    for path in sorted([*BLOG.glob("*.md"), *BLOG.glob("*/index.md")]):
        if path.name == "_index.md":
            continue
        try:
            fm = front_matter(path)
        except (ValueError, tomllib.TOMLDecodeError) as e:
            problems.append(f"{path.relative_to(ROOT)}: {e}")
            continue
        problems += [f"{path.relative_to(ROOT)}: {e}" for e in tag_problems(fm, vocab)]
    for p in problems:
        print(p, file=sys.stderr)
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
