"""Offline steering signals for the next ChipSeeker search round. No network or model."""
from __future__ import annotations

import argparse
from collections import defaultdict, deque
import json
from pathlib import Path
import re
import unicodedata


def _words(text):
    text = unicodedata.normalize("NFKC", str(text or "")).casefold()
    return " ".join(re.findall(r"[^\W_]+", text))


def title_facets(plan):
    """Local hints only. Never include these in a request or its checkpoint fingerprint."""
    scope = plan.get("scope")
    groups = scope.get("title_facets", {}) if isinstance(scope, dict) else {}
    if not isinstance(groups, dict):
        raise ValueError("scope.title_facets must be an object of alias lists.")
    facets = {}
    for group, terms in groups.items():
        if (not group.strip() or not isinstance(terms, list) or not terms
                or any(not isinstance(term, str) or not _words(term) for term in terms)):
            raise ValueError("Use named title facets with nonempty lists of literal phrases.")
        facets[group] = sorted({" " + _words(term) + " " for term in terms})
    return facets


def _screen_order(rows, preferred):
    # Reserve every fourth turn for the best unseen original result. A narrow
    # title vocabulary must leave room for new terms and embedded circuits.
    baseline = deque(rows)
    focused = deque(index for index in rows if index in preferred)
    order = []
    seen = set()
    while len(order) < len(rows):
        queue = baseline if len(order) % 4 == 3 else focused
        while queue and queue[0] in seen:
            queue.popleft()
        if not queue:
            queue = baseline
            while queue and queue[0] in seen:
                queue.popleft()
        index = queue.popleft()
        seen.add(index)
        order.append(index)
    return order


def _next_round(union, plan, signals):
    """Suggest work to the agent, never authorize calls or declare saturation."""
    scope = plan.get("scope")
    goal = scope.get("search_goal") if isinstance(scope, dict) else None
    quota = union.get("quota") or {}
    blockers = []
    depth = "unconfirmed"
    if union.get("quota_refreshed") is not True:
        blockers.append("refresh_quota")
    elif quota.get("unlimited") is True:
        depth = "full"
    elif type(quota.get("credits_left")) is not int:
        blockers.append("refresh_quota")
    else:
        depth = "adaptive"
        if quota["credits_left"] <= 0:
            blockers.append("wait_for_reserved" if quota.get("credits_reserved") else "credits_exhausted")
    if goal == "representative":
        depth = "representative"

    limit = plan.get("max_api_requests")
    slots = None
    if type(limit) is int:
        slots = max(0, limit - len(plan.get("queries") or []))
        if not slots:
            blockers.append("explicit_request_limit")

    # A screened lead outranks title heuristics. Raw hit counts never prove yield.
    notes = {}
    branches = plan.get("search_map")
    for branch in branches if isinstance(branches, list) else []:
        if isinstance(branch, dict) and isinstance(branch.get("query_ids"), list):
            notes.update((qid, branch) for qid in branch["query_ids"] if isinstance(qid, str))
    tails = []
    for signal in signals:
        if not signal["possibly_truncated"]:
            continue
        note = notes.get(signal["query_id"], {})
        if note.get("resolved") is True:
            continue
        gain = note.get("qualified_gain")
        if note.get("tail_promising") is True:
            reason = "promising_tail"
        elif type(gain) is int and gain > 0:
            reason = "qualified_gain"
        elif gain == 0 and note.get("tail_promising") is False:
            continue
        else:
            reason = "inspect_tail"
        tails.append((reason, signal))
    priority = {"promising_tail": 0, "qualified_gain": 1, "inspect_tail": 2}
    tails.sort(key=lambda item: (priority[item[0]],
                                 -(item[1]["tail_all_facets"] or 0), -item[1]["tail_exclusive"]))
    return {
        "search_goal": goal, "depth": depth, "new_request_blockers": blockers,
        "remaining_explicit_slots": slots,
        "inspect_tails": [{"query_id": s["query_id"], "reason": reason} for reason, s in tails],
    }


def build_feedback(union, plan):
    """Return 1-based indices into union.papers. Never rewrite or drop a discovery."""
    facets = title_facets(plan)
    searches = union["searches"]
    complete = {q["query_id"]: q for q in searches if q["status"] == "completed"
                and q.get("purpose", "discovery") == "discovery" and not q.get("identity_lookup")
                and q.get("query_role") != "metadata"}
    papers = union["papers"] if "papers" in union else union["results"]
    if any(not q.get("query_id") for q in searches) or len({q["query_id"] for q in searches}) != len(searches):
        raise ValueError("Replay requires a unique ID for each query.")
    ranks = {qid: {} for qid in complete}
    by_paper = defaultdict(set)
    matched = dict.fromkeys(facets, 0)
    preferred = set()
    keyword_only = set()
    for index, paper in enumerate(papers, 1):
        for hit in paper.get("retrievals", []):
            qid = hit.get("query_id")
            if (qid not in complete or hit.get("purpose", "discovery") != "discovery"
                    or hit.get("query_role") == "metadata"):
                continue
            by_paper[index].add(qid)
            rank = hit.get("rank")
            if isinstance(rank, int) and rank > 0:
                ranks[qid][index] = min(rank, ranks[qid].get(index) or rank)
            else:
                ranks[qid].setdefault(index, None)
        if index not in by_paper:
            continue
        if all(complete[q].get("mode") == "keyword" for q in by_paper[index]):
            keyword_only.add(index)
        title = " " + _words(paper.get("title")) + " "
        tags = [name for name, terms in facets.items() if any(t in title for t in terms)]
        for tag in tags:
            matched[tag] += 1
        if facets and len(tags) == len(facets):
            preferred.add(index)

    order = _screen_order(by_paper, preferred)
    # Preserve the collector's operating-vs-comparison precedence in classified slots.
    slots = [pos for pos, idx in enumerate(order)
             if papers[idx-1].get("rate_evidence") in ("operating", "comparison")]
    classified = [order[pos] for pos in slots]
    classified.sort(key=lambda idx: papers[idx-1]["rate_evidence"] != "operating")
    for pos, idx in zip(slots, classified):
        order[pos] = idx

    signals = []
    seen = set()
    for qid, query in complete.items():
        hits = ranks[qid]
        new = hits.keys() - seen
        seen.update(hits)
        exclusive = {idx for idx in hits if len(by_paper[idx]) == 1}
        limit = int(query.get("top_k") or 0)
        capped = bool(query.get("possibly_truncated") or
                      (limit and (query.get("result_count") or 0) >= limit))
        tail = {idx for idx, rank in hits.items() if limit and rank and rank > 0.8 * limit}
        signals.append({
            "query_id": qid, "family": query.get("query_family") or qid,
            "unique": len(hits), "new_in_plan_order": len(new), "exclusive": len(exclusive),
            "new_all_facets": len(new & preferred) if facets else None,
            "possibly_truncated": capped, "unknown_rank": list(hits.values()).count(None),
            "exclusive_sample": [idx for idx in order if idx in exclusive][:5],
            "tail_exclusive": len(tail & exclusive),
            "tail_sample": [idx for idx in order if idx in tail][:5],
            "all_facets": len(preferred.intersection(hits)) if facets else None,
            "tail_all_facets": len(preferred & tail) if facets else None,
        })

    return {
        "schema": "chipseeker-search-feedback/v1",
        "union_generated_at": union.get("generated_at"),
        "index_base": 1,
        "next_round": _next_round(union, plan, signals),
        "unfinished": {q["query_id"]: q["status"] for q in searches if q["status"] != "completed"},
        "discovery_count": len(order),
        "excluded_from_discovery": [i for i in range(1, len(papers)+1) if i not in by_paper],
        "depth": {str(n): len({idx for rows in ranks.values() for idx, rank in rows.items()
                               if rank and rank <= n}) for n in (20, 50, 100, 200)},
        "queries": signals,
        "title_facets": {key: [v.strip() for v in values] for key, values in facets.items()},
        "facet_counts": matched,
        "all_facets": sorted(preferred),
        "keyword_only": sorted(keyword_only),
        "screen_order": order,
    }


def main():
    from chipseeker_remote import _write_json

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--union", required=True, type=Path)
    parser.add_argument("--query-spec", type=Path)
    parser.add_argument("--output", required=True, type=Path)
    args = parser.parse_args()
    if any(args.output.resolve() == p.resolve() for p in (args.union, args.query_spec) if p):
        parser.error("Use a separate feedback output")
    plan = json.loads(args.query_spec.read_text("utf-8-sig")) if args.query_spec else {}
    union = json.loads(args.union.read_text("utf-8-sig"))
    report = build_feedback(union, plan)
    _write_json(args.output, report)
    print(f"{report['discovery_count']} discoveries, {len(report['unfinished'])} unfinished queries")


if __name__ == "__main__":
    main()
