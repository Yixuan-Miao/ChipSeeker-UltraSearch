"""Connect remote collection, agent gap checks and evidence-screened reports."""

import json
from collections import defaultdict
from pathlib import Path
import re

from chipseeker_remote import _write_json
from review_policy import (_evidence, _external_only, _matches_exclusion, apply_review_policy,
                           plan_gap_checks, record_gap_check, resolve_policy)
from work_versions import (confirmed_relations, deduplicate_publications, discover_reference_gaps,
                           is_formal_publication, normalize_doi, publication_key, reference_title_key, suggest_versions)


def load_json(path):
    return json.loads(path.read_text(encoding="utf-8-sig")) if path.is_file() else {}


def prepare_review(payload, data_dir, *, union=None):
    """Refresh observations from the collector without accepting unscreened candidates."""
    payload = dict(payload)
    plan = load_json(data_dir / "queries.json")
    if union is None:
        union = load_json(data_dir / "union.json")
    options = dict(payload.get("review_policy") or {})
    if "max_api_requests" in plan:
        limit = plan["max_api_requests"]
        if type(limit) is not int or limit < 0:
            raise ValueError("max_api_requests must be a nonnegative integer")
        # Registered IDs include pending requests. Replaying the same plan reuses checkpoints.
        options["remaining_api_budget"] = max(0, limit - len(plan.get("queries") or []))
    if "max_external_checks" in plan:
        limit = plan["max_external_checks"]
        if type(limit) is not int or limit < 0:
            raise ValueError("max_external_checks must be a nonnegative integer")
        attempted = sum(receipt.get("attempts", 1) for receipt in (payload.get("gap_checks") or {}).values()
                        if receipt.get("channel") == "external")
        options["remaining_external_budget"] = max(0, limit - attempted)
    if plan.get("library_only") is True:
        options["external_check"] = False
        options["library_only"] = True
    payload["review_policy"] = options
    summary = dict(payload.get("summary") or {})
    scope = plan.get("scope")
    if isinstance(scope, dict) and "search_goal" in scope:
        summary["search_goal"] = scope["search_goal"]
    if "searches" in union or plan.get("queries"):
        searches = [dict(q) for q in union.get("searches", payload.get("searches") or [])]
        states = {q["query_id"]: q.get("status", "not_run") for q in searches if q.get("query_id")}
        for entry in plan.get("queries") or []:
            qid = entry.get("id")
            if qid and qid not in states:
                states[qid] = "not_run"
                searches.append({"query_id": qid, "status": "not_run"})
        # Share screened tail decisions with review-next without inventing an
        # external branch for every entry in the local search map.
        notes = {}
        for branch in plan.get("search_map") or []:
            if isinstance(branch, dict) and isinstance(branch.get("query_ids"), list):
                for qid in branch["query_ids"]:
                    notes[qid] = {k: branch[k] for k in ("qualified_gain", "tail_promising", "resolved",
                                                        "priority", "partition_by", "partition_cost") if k in branch}
        for query in searches:
            if query.get("query_id") in notes:
                query["screening_hint"] = notes[query["query_id"]]
        explicit_titles = {entry["id"]: entry["exact_titles"] for entry in plan.get("queries") or []
                           if entry.get("id") and entry.get("exact_titles")}
        for query in searches:
            if query.get("identity_lookup") and query.get("query_id") in explicit_titles:
                query["exact_titles"] = explicit_titles[query["query_id"]]
        payload["searches"] = searches
        for key in ("successful_queries", "failed_queries", "pending_queries", "unique_papers"):
            if key in union.get("summary", {}):
                summary[key] = union["summary"][key]
        unresolved = summary.get("unresolved_query_ids", [])
        if isinstance(unresolved, list):
            outstanding = [qid for qid in unresolved if states.get(qid) != "completed"]
            outstanding.extend(qid for qid, state in states.items() if state != "completed")
            summary["unresolved_query_ids"] = list(dict.fromkeys(outstanding))
            # Do not clear a partial literature review just because an unrelated
            # batch finished. Only close failed IDs that actually recovered.
            recovered = summary.get("status") == "partial" and unresolved and all(
                states.get(qid) == "completed" for qid in unresolved)
            if (not outstanding and union.get("status") == "completed"
                    and (summary.get("status") in {"running", "queued", "pending"} or recovered)):
                summary["status"] = "completed"
    if summary:
        payload["summary"] = summary
    return payload


def plan_review(payload):
    policy = resolve_policy(payload.get("review_policy"), payload.get("generated_at"))
    result = plan_gap_checks(
        payload.get("research_branches") or [], payload.get("searches") or [], payload.get("source_checks") or [],
        reference_leads=payload.get("reference_leads") or [], max_checks=policy["max_gap_checks"],
        remaining_budget=policy.get("remaining_budget"), remaining_api_budget=policy.get("remaining_api_budget"),
        completed_checks=payload.get("gap_checks") or {}, allow_external=policy["external_check"],
        remaining_external_budget=policy.get("remaining_external_budget"),
    )
    reviewed = {publication_key(paper) for paper in payload.get("papers") or []}
    reviewed.update("doi:" + normalize_doi(doi) for doi in payload.get("gap_screened_dois") or [])
    queue = {}
    if policy["external_check"]:
        for receipt in (payload.get("gap_checks") or {}).values():
            for paper in receipt.get("discoveries") or []:
                if any(_matches_exclusion(paper, entry) for entry in payload.get("manual_exclusions") or []):
                    continue
                identity = publication_key(paper)
                if identity not in reviewed:
                    item = queue.setdefault(identity, {**paper, "gap_receipt_keys": []})
                    item["gap_receipt_keys"].append(receipt["cache_key"])
    result["screening_candidates"] = list(queue.values())
    return result


def record_review_outcome(payload, receipt):
    plan = plan_review(payload)
    checks = plan["checks"] + [item for item in plan["deferred_checks"] if item["channel"] == "index"]
    check = next((item for item in checks if item["cache_key"] == receipt["cache_key"]), None)
    if check is None:
        raise ValueError("Unknown, already completed, or disabled gap; inspect the current review plan")
    outcome = receipt["status"]
    evidence = receipt.get("evidence") or []
    papers = receipt.get("discoveries") or []
    if papers and (check["channel"] != "external" or outcome != "completed_found"):
        raise ValueError("External discoveries belong to a completed_found external receipt")
    if outcome in {"completed_found", "completed_no_match"} and check["channel"] == "external" and not _evidence(evidence):
        raise ValueError("A completed external check requires source evidence and a location")
    if papers and any(not paper.get("title") or not re.fullmatch(r"10\.\d{4,9}/\S+", normalize_doi(paper.get("doi")))
                      or not is_formal_publication(paper)
                      or not _evidence(paper.get("publication_evidence")) for paper in papers):
        raise ValueError("A discovered candidate requires verified formal metadata and source location")
    candidates = [{**paper, "origin": "external_primary_source"} for paper in papers]
    result = record_gap_check(payload, check, outcome, evidence=evidence, query_ids=receipt.get("query_ids") or [],
                              discoveries=candidates)
    if receipt.get("version_relations"):
        catalog = (payload.get("papers") or []) + candidates
        relations = confirmed_relations(receipt["version_relations"], catalog)
        if len(relations) != len(receipt["version_relations"]):
            raise ValueError("Version relations require explicit evidence and both verified formal records")
        saved = result.setdefault("version_relations", [])
        saved.extend(item for item in relations if item not in saved)
    return result


def _screened_yield(searches, rows, eligible, audited):
    """Count distinct qualifying works, not repeated queries or attached versions."""
    queries = {q["query_id"]: q for q in searches if q.get("query_id") and q.get("status") == "completed"
               and q.get("purpose", "discovery") == "discovery" and not q.get("identity_lookup")
               and q.get("query_role") != "metadata"}
    hits = defaultdict(set)
    tails = defaultdict(set)
    keywords = defaultdict(dict)
    for item in rows:
        key = publication_key(item)
        work = eligible.get(key)
        for hit in item.get("retrievals") or []:
            qid = hit.get("query_id")
            if qid not in queries or hit.get("purpose") == "metadata" or hit.get("query_role") == "metadata":
                continue
            hits[qid].add(key)
            limit, rank = queries[qid].get("top_k"), hit.get("rank")
            if work and limit and type(rank) is int and rank > 0.8 * int(limit):
                tails[qid].add(work)
        terms = item.get("keywords")
        if work and isinstance(terms, list):
            for value in terms:
                term = reference_title_key(value)
                if len(term) >= 3:
                    keywords[term][work] = key
    seen = set()
    counts = []
    for qid in queries:
        works = {eligible[k] for k in hits[qid] if k in eligible}
        counts.append({"query_id": qid, "candidates": len(hits[qid]), "not_screened": len(hits[qid] - audited),
                       "qualified_works": len(works), "new_in_plan_order": len(works - seen),
                       "qualified_tail_works": len(tails[qid])})
        seen.update(works)
    used = " ".join(reference_title_key(q.get("query")) for q in queries.values())
    aliases = [{"term": term, "works": len(ids), "examples": list(ids.values())[:3]}
               for term, ids in keywords.items() if len(ids) >= 2 and term not in used]
    aliases.sort(key=lambda row: (-row["works"], row["term"]))
    return counts, aliases[:12]


def _research_hints(payload, union, baseline):
    """Proposals stay local and have no effect on eligibility or request budgets."""
    screened = apply_review_policy({**payload, "papers": deduplicate_publications(payload["papers"])})
    ledger = screened["manual_exclusions"]
    seeds = screened["papers"]
    prior = (baseline or {}).get("publications", [])
    rows = union.get("papers") or union.get("results") or []
    audited = {publication_key(p) for p in payload["papers"]}
    eligible = {publication_key(p): p["work_id"] for p in seeds}
    counts, aliases = _screened_yield(payload.get("searches") or [], rows, eligible, audited)

    def permitted(paper):
        if screened["review_policy"].get("library_only") and _external_only(paper):
            return False
        return not any(_matches_exclusion(paper, entry) for entry in ledger)

    anchors = seeds + [p for p in prior if permitted(p)]
    pool = [p for p in rows if permitted(p)]
    versions = suggest_versions(anchors, pool + seeds, payload.get("version_relations") or [])
    by_title = defaultdict(list)
    for index, item in enumerate(rows, 1):
        by_title[reference_title_key(item.get("title"))].append(index)
    sources = payload.get("gap_sources") or []
    references = discover_reference_gaps(anchors, sources, [])["leads"]
    known_titles = {reference_title_key(p.get("title")) for p in [*prior, *payload["papers"]]}
    checked = {reference_title_key(title): q for q in payload.get("searches") or []
               if q.get("identity_lookup") for title in q.get("exact_titles") or []}
    leads = []
    for lead in references:
        key = reference_title_key(lead["title"])
        if key in known_titles:
            continue
        indices = [i for i in by_title[key] if permitted(rows[i-1])]
        if by_title[key] and not indices:
            continue
        if indices:
            lead.update(status="screen_existing", union_indices=indices)
        elif key in checked:
            query = checked[key]
            lead.update(status="inspect_identity_check", query_id=query["query_id"],
                        query_status=query.get("status"), batch_results=query.get("result_count"))
        elif lead.get("status") == "title_lookup_required":
            lead["selector"] = {"mode": "keyword", "exact_titles": [lead["title"]], "venues": [],
                                "years": [1800, 2100], "result_view": "standard", "abstract_chars": 6000}
        leads.append(lead)
    return {"query_yield": counts, "keyword_leads": aliases, "version_leads": versions,
            "reference_hints": leads}


def review_workspace(data_dir, receipt_path=None):
    from research_history import load_baseline

    source = data_dir / "papers.json"
    payload = load_json(source)
    if not isinstance(payload.get("papers"), list):
        raise ValueError("Write initial screening decisions in papers.json before planning follow-ups")
    union = load_json(data_dir / "union.json")
    baseline = load_baseline(data_dir)
    prepared = prepare_review(payload, data_dir, union=union)
    if receipt_path:
        receipt = load_json(Path(receipt_path))
        if not receipt.get("cache_key") or not receipt.get("status"):
            raise ValueError("Gap receipt needs a cache_key and status")
        updated = record_review_outcome(prepared, receipt)
        payload["gap_checks"] = updated["gap_checks"]
        if "version_relations" in updated:
            payload["version_relations"] = updated["version_relations"]
        _write_json(source, payload)
        prepared = prepare_review(payload, data_dir, union=union)
    if baseline:
        for key in ("manual_exclusions", "version_relations"):
            prepared[key] = [*(prepared.get(key) or []), *baseline[key]]
    result = plan_review(prepared)
    result.update(_research_hints(prepared, union, baseline))
    path = data_dir / "review-next.json"
    _write_json(path, result)
    return {"plan": str(path), "checks": len(result["checks"]), "deferred": len(result["deferred_checks"]),
            "next_round": sum(item["status"] == "next_round" for item in result["deferred_checks"]),
            "screening_candidates": len(result["screening_candidates"]), "version_leads": len(result["version_leads"]),
            "reference_hints": len(result["reference_hints"]), "keyword_leads": len(result["keyword_leads"])}
