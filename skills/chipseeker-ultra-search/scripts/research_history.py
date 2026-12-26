"""Local comparison of independent search runs. No network, credentials or checkpoint reuse."""
from collections import Counter
import json
from pathlib import Path
import re

from review_policy import _expand_version_exclusions, _matches_exclusion
from work_versions import confirmed_relations, is_formal_publication, normalize_doi, publication_key, reference_title_key


FILE = "search-baseline.json"
SCHEMA = "ultrasearch-baseline/v1"
LABELS = {"new": "新增收录", "version": "新增关联版本", "formal": "补齐出版证据",
          "verify": "身份待核", "known": "此前已收录"}


def load_baseline(data):
    path = Path(data) / FILE
    if not path.is_file():
        return None
    baseline = json.loads(path.read_text(encoding="utf-8-sig"))
    if (not isinstance(baseline, dict) or baseline.get("schema") != SCHEMA
            or any(not isinstance(baseline.get(key), list)
                   or not all(isinstance(row, dict) for row in baseline[key])
                   for key in ("publications", "manual_exclusions", "version_relations"))):
        raise ValueError("Expected an UltraSearch baseline created by init --baseline.")
    return baseline


def _compact(paper):
    item = {key: paper[key] for key in ("title", "year", "venue", "venue_name", "authors", "publication_status",
                                        "origin", "source_in_current_corpus") if key in paper}
    item["doi"] = normalize_doi(paper.get("doi"))
    item["formal"] = is_formal_publication(paper)
    return item


def snapshot(data):
    """Carry forward only reviewed identities, verified edges and explicit exclusions."""
    source = data / "report-data.json"
    if not source.is_file():
        raise ValueError("Baseline needs a previous workspace with a rendered report-data.json.")
    report = json.loads(source.read_text(encoding="utf-8-sig"))
    if not isinstance(report, dict) or not isinstance(report.get("papers"), list):
        raise ValueError("Invalid previous report.")
    previous = load_baseline(data) or {}
    history = {publication_key(p): p for p in previous.get("publications", [])}
    rows = [p for work in report["papers"] for p in [work, *(work.get("versions") or [])]]
    for paper in rows:
        key = publication_key(paper)
        if is_formal_publication(paper) or not history.get(key, {}).get("formal"):
            history[key] = _compact(paper)
    relations = confirmed_relations(report.get("version_relations"), rows)
    relations = confirmed_relations([*(previous.get("version_relations") or []), *relations])
    ledger = list(previous.get("manual_exclusions") or [])
    # The user may have excluded another paper since the last render.
    screened = data / "papers.json"
    raw = json.loads(screened.read_text(encoding="utf-8-sig")) if screened.is_file() else {}
    for doc in (report, raw):
        for entry in doc.get("manual_exclusions") or []:
            if entry not in ledger:
                ledger.append(entry)
    _expand_version_exclusions(ledger, relations)
    gaps = report.get("gap_check_plan") or {}
    pending = [{key: gap[key] for key in ("action", "source_id", "branch_id", "lead_id", "query_id",
                                          "reason", "priority", "previous_status") if key in gap}
               for gap in [*gaps.get("checks", []), *gaps.get("deferred_checks", [])]]
    return {"schema": SCHEMA, "title": report.get("title"), "as_of": report.get("generated_at"),
            "unresolved_query_ids": (report.get("summary") or {}).get("unresolved_query_ids", []),
            "partial": report.get("partial"), "previous_gaps": pending, "publications": list(history.values()),
            "version_relations": relations, "manual_exclusions": ledger}


def _preprint(paper):
    return (paper.get("publication_status") in {"preprint", "posted-content", "submitted"}
            or bool(re.search(r"arxiv|preprint", str(paper.get("venue_name") or paper.get("venue", "")), re.I)))


class History:
    def __init__(self, baseline):
        self.ledger = baseline["manual_exclusions"]
        self.by_doi = {p["doi"]: p for p in baseline["publications"] if p.get("doi")}
        self.titles = {reference_title_key(p.get("title")) for p in baseline["publications"] if p.get("title")}

    def classify(self, paper):
        if any(_matches_exclusion(paper, entry) for entry in self.ledger):
            return "excluded"
        old = self.by_doi.get(normalize_doi(paper.get("doi")))
        if old:
            if not old.get("formal") and is_formal_publication(paper):
                return "formal"
            if _preprint(old) and not _preprint(paper):
                return "verify"
            return "known"
        # Never promote a similar title to a shared work, even in the same year.
        if reference_title_key(paper.get("title")) in self.titles:
            return "verify"
        return "new"


def prioritize(baseline, papers, order):
    history = History(baseline)
    groups = {name: [] for name in ("new", "formal", "verify", "known", "excluded")}
    for index in order:
        groups[history.classify(papers[index - 1])].append(index)
    return groups


def annotate_report(model, baseline):
    history = History(baseline)
    counts = Counter()
    for work in model["papers"]:
        members = [work, *work["_versions"]]
        statuses = [history.classify(p) for p in members]
        # Only the renderer's evidence-confirmed groups can establish an extension.
        if "known" in statuses or "formal" in statuses:
            statuses = ["version" if s in {"new", "verify"} and normalize_doi(p.get("doi")) not in history.by_doi
                        else s for p, s in zip(members, statuses)]
        for member, status in zip(members, statuses):
            member["publication_change"] = status
            member["_publication_label"] = LABELS[status]
        label = next(key for key in ("version", "formal", "verify", "new", "known") if key in statuses)
        work["work_change"] = label
        counts[label] += 1
    model["changes"] = {"baseline_date": baseline.get("as_of"), "baseline_publications": len(baseline["publications"]),
                        "counts": {key: counts[key] for key in LABELS}}
    model["change_summary"] = "相对历次已收录记录：" + " · ".join(
        f"{LABELS[key]} {counts[key]}" for key in LABELS if counts[key] or key == "new"
    ) + "。新增指本次首次收录，不等于近期发表。"
