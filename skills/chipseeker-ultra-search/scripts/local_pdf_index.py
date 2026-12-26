"""Read an explicitly configured, local JSONL manifest. No network or writes."""
from __future__ import annotations

import argparse
import json
import os
import re
import sys
import unicodedata
from functools import lru_cache
from pathlib import Path

POINTER = Path.home() / ".chipseeker" / "local-pdf-index"


def _identity(value):
    value = str(value or "").strip().lower()
    return re.sub(r"^(?:https?://(?:dx\.)?doi\.org/|doi:\s*)", "", value).strip()


def _title(value):
    title = unicodedata.normalize("NFKC", str(value or "")).casefold()
    title = re.sub(r"^\s*(?:paper\s+)?\d{1,2}\.\d{1,2}(?:[:\s]+|$)", "", title)
    return re.sub(r"[\W_]+", " ", title).strip()


class LocalIndex:
    def __init__(self, index):
        self.root = index.parent.resolve()
        self.entries = {}
        self.titles = {}
        with index.open(encoding="utf-8-sig") as stream:
            for line in stream:
                row = json.loads(line)
                key = _identity(row["id"])
                if not key or key in self.entries:
                    raise ValueError("Invalid or duplicate PDF id")
                self.entries[key] = row
                title = (str(row["year"]), _title(row["title"]))
                self.titles[title] = key if title not in self.titles else None

    def lookup(self, paper):
        key = _identity(paper.get("doi") or paper.get("doi_link"))
        if key:
            # Never substitute a publication with a different DOI, even for identical titles.
            return self.location(key)
        title = _title(paper.get("title"))
        if len(title) < 24:
            return None
        key = self.titles.get((str(paper.get("year")), title))
        if not key:
            return None
        row = self.entries[key]
        venue = str(paper.get("venue_name") or paper.get("venue") or "").upper()
        if venue and venue not in {"UNKNOWN", "OTHER"}:
            aliases = {"ISSCC": "INTERNATIONAL SOLID STATE CIRCUITS CONFERENCE",
                       "JSSC": "JOURNAL OF SOLID STATE CIRCUITS"}
            name = row["venue"].upper()
            if name not in venue and aliases.get(name, name) not in _title(venue).upper():
                return None
        return self.location(key)

    def location(self, key):
        row = self.entries.get(key)
        if not row:
            return None
        try:
            rel = Path(row["file"])
            if rel.anchor or ".." in rel.parts or rel.suffix.lower() != ".pdf":
                return None
            path = (self.root / rel).resolve(strict=True)
            if not path.is_relative_to(self.root) or path.suffix.lower() != ".pdf":
                return None
            stat = path.stat()
            if not path.is_file() or (stat.st_size, stat.st_mtime_ns) != (row["size"], row["mtime_ns"]):
                return None
            first, last = row["page_start"], row["page_end"]
            if type(first) is not int or type(last) is not int or not 1 <= first <= last:
                return None
            md = path.with_suffix(".md")
            if row["match"] != "single":
                md = path.with_name(f"{path.stem}.p{first:04d}-{last:04d}.md")
            return {
                "id": key, "path": str(path), "page_start": first, "page_end": last,
                "uri": f"{path.as_uri()}#page={first}", "match": row["match"],
                "needs_ocr": bool(row.get("needs_ocr")), "markdown_path": str(md),
            }
        except (KeyError, ValueError, TypeError, RuntimeError, OSError):
            return None


@lru_cache(maxsize=1)
def _read_index(path, mtime_ns, size):
    return LocalIndex(path)


def local_index(pointer=POINTER):
    try:
        value = os.environ.get("CHIPSEEKER_LOCAL_PDF_INDEX")
        if value is None:
            value = pointer.read_text(encoding="utf-8-sig").strip()
        path = Path(value)
        if not path.is_absolute():
            return None
        stat = path.stat()
        return _read_index(path, stat.st_mtime_ns, stat.st_size)
    except (OSError, ValueError, AttributeError, KeyError, TypeError):
        return None


def attach(response, index):
    """Annotate finished results only. Never add local paths to service requests."""
    items = response.get("papers") or response.get("results") or []
    hits = 0
    for item in items:
        cached = item.pop("local_pdf", None)
        if isinstance(cached, dict) and item.get("local_pdf_path") == cached.get("path"):
            item.pop("local_pdf_path", None)
        location = index.lookup(item) if index else None
        if location:
            item["local_pdf"] = location
            item["local_pdf_path"] = location["path"]
            hits += 1
    if index is None:
        response.pop("local_pdf_summary", None)
    else:
        response["local_pdf_summary"] = {"matched": hits, "checked": len(items)}


def check(payload, index):
    if isinstance(payload, dict):
        payload = payload.get("papers", payload.get("results"))
    if not isinstance(payload, list):
        raise ValueError("Expected a list, papers.json, report-data.json or a search union.")
    records = []
    for work in payload:
        for paper in [work, *(work.get("versions") or [])]:
            match = index.lookup(paper) if index else None
            row = {k: paper.get(k) for k in ("title", "year", "venue", "doi")}
            row["status"] = "matched" if match else ("unresolved" if index else "index_unavailable")
            if match:
                row["local_pdf"] = match
            records.append(row)
    return {"index_available": bool(index), "checked": len(records),
            "matched": sum("local_pdf" in row for row in records), "records": records}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", required=True, type=Path, help="JSON list or search/report JSON file")
    args = parser.parse_args()
    try:
        result = check(json.loads(args.check.read_text(encoding="utf-8-sig")), local_index())
    except (OSError, ValueError, AttributeError, TypeError) as exc:
        parser.error(str(exc))
    sys.stdout.buffer.write((json.dumps(result, ensure_ascii=False) + "\n").encode("utf-8"))
