"""Offline coverage and screening audit. Never edits retrievals or submits queries."""
from pathlib import Path
import argparse, json, re, unicodedata

def norm(t):
    return re.sub(r'[\W_]+','',unicodedata.normalize('NFKC',str(t or '')).casefold())

def doi(p):
    return re.sub(r'^(https?://(dx\.)?doi\.org/|doi:\s*)','',str(p.get('doi') or '').strip().casefold())

def same(a,b):
    if doi(a) and doi(b):
        return doi(a)==doi(b)
    return (bool(a.get("year")) and str(a["year"]) == str(b.get("year") or "")
            and bool(norm(a.get("title"))) and norm(a.get("title")) == norm(b.get("title")))

def load(path):
    data=json.loads(Path(path).read_text(encoding='utf-8-sig'))
    if isinstance(data, list):
        return data
    rows = data["papers"] if "papers" in data else data["results"]
    # Older unions did not always label the retrieval itself as a lookup.
    metadata = {q["query_id"] for q in data.get("searches", []) if q.get("query_id") and
                (q.get("identity_lookup") or q.get("query_role") == "metadata" or q.get("purpose") == "metadata")}
    if metadata:
        for paper in rows:
            for hit in paper.get("retrievals", []):
                if hit.get("query_id") in metadata:
                    hit["purpose"] = "metadata"
    return rows

def _title_terms(paper):
    title = unicodedata.normalize("NFKC", str(paper.get("title") or "")).casefold()
    title = re.sub(r"\bgallium[\s-]+arsenide\b", "gaas", title)
    title = re.sub(r"\bindium[\s-]+phosphide\b", "inp", title)
    return set(re.findall(r"[^\W_]+", title)) - {"a", "an", "the", "and", "in", "of", "for", "with", "on"}


def _possible_versions(ref, candidates):
    """Conservative title leads for manual checking. Never merge or credit them."""
    target = _title_terms(ref)
    if len(target) < 5:
        return []
    leads = []
    for paper, terms in candidates:
        try:
            if abs(int(ref["year"]) - int(paper.get("year"))) > 2:
                continue
        except (KeyError, TypeError, ValueError):
            continue
        common = target & terms
        exact = norm(ref["title"]) == norm(paper.get("title"))
        if not exact and (len(common) < 6 or len(common) / len(target | terms) < 0.80):
            continue
        if same(ref, paper):
            continue
        leads.append({
            "reason": "same_title" if exact else "similar_title",
            "title": paper["title"], "year": paper["year"], "doi": doi(paper),
            "venue": paper.get("venue_name") or paper.get("venue", ""),
            "url": paper.get("doi_link") or paper.get("source_url") or paper.get("pdf_link", ""),
            "query_ids": sorted({r["query_id"] for r in paper.get("retrievals", []) if r.get("query_id")}),
        })
    return leads


def audit(catalog, union, screened=None):
    out = []
    candidates = [(paper, _title_terms(paper)) for paper in union]
    for ref in catalog:
        hits = [p for p in union if same(ref, p)]
        rr = [r for p in hits for r in p.get("retrievals", [])]
        ranks = {}
        for hit in rr:
            if hit.get("purpose") == "discovery" and hit.get("query_id"):
                key, rank = hit["query_id"], hit.get("rank")
                if key not in ranks or (rank is not None and (ranks[key] is None or rank < ranks[key])):
                    ranks[key] = rank
        status = "unclassified"
        if ranks:
            status = "discovery"
        elif not hits:
            status = "missing"
        elif rr and all(r.get("purpose") == "metadata" for r in rr):
            status = "metadata_only"
        keep = None if screened is None else any(same(ref, p) for p in screened)
        leads = _possible_versions(ref, candidates) if status != "discovery" else []
        out.append(dict(ref, status=status, ranks=ranks, retained=keep, possible_versions=leads))
    statuses = ("discovery", "missing", "metadata_only", "unclassified")
    return {
        "total": len(out),
        "counts": {s: sum(x["status"] == s for x in out) for s in statuses},
        "references_with_version_leads": sum(bool(x["possible_versions"]) for x in out),
        "review_queue": [x for x in out if x["status"] != "discovery" or x["retained"] is False],
        "records": out,
    }


def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--catalog',default=Path(__file__).resolve().parents[1]/'references/cryogenic_amplifiers.json')
    for arg in ('union','output','papers','since','until','venues'):
        ap.add_argument('--'+arg,required=arg in ('union','output'))
    a=ap.parse_args()
    if Path(a.output).resolve() in {Path(p).resolve() for p in (a.catalog,a.union,a.papers) if p}:
        ap.error('Use a separate audit output')
    refs=[x for x in load(a.catalog) if int(a.since or 0)<=int(x['year'])<=int(a.until or 9999) and
          (not a.venues or norm(x['series']) in {norm(v) for v in a.venues.split(',')})]
    if not refs: ap.error('Empty reference scope')
    result=audit(refs,load(a.union),load(a.papers) if a.papers else None)
    cells=sorted({(x['series'],x['year']) for x in refs})
    result['unrecalled_reference_cells']=[c for c in cells if not any((x['series'],x['year'])==c and x['status']=='discovery' for x in result['records'])]
    Path(a.output).write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf8')
    print(result['total'],result['counts'],'review',len(result['review_queue']))

if __name__=='__main__':
    main()
