"""End-to-end update runs and evidence-safe follow-up suggestions."""
import json
from pathlib import Path
import subprocess
import sys

import pytest

ROOT = Path(__file__).resolve().parents[1]
SCRIPTS = ROOT / "skills/chipseeker-ultra-search/scripts"
sys.path.insert(0, str(SCRIPTS))
import research_history as history
import research_output as output
import review_workflow as workflow
import search_feedback
import work_versions as versions


def read(path):
    return json.loads(path.read_text(encoding="utf-8-sig"))


def put(path, value):
    path.write_text(json.dumps(value), encoding="utf-8-sig")


def cli(*args):
    return json.loads(subprocess.check_output([sys.executable, "-B", str(SCRIPTS / "research_output.py"), *args]))


@pytest.fixture
def sample():
    return read(ROOT / "tests/fixtures/publication_evidence.json")


def run(parent, name, papers, baseline=None, **kwargs):
    path = output.init_workspace(parent, name, baseline=baseline)
    put(path / output.DATA_DIR / "papers.json", {"papers": papers, "review_policy": {}, **kwargs})
    output.render_workspace(path)
    return path


def test_independent_run_shows_new_version_without_copying_raw_data(tmp_path, sample):
    journal, conference = sample["papers"][:2]
    old = run(tmp_path, "LNA", [dict(conference, abstract="DO_NOT_COPY", local_pdf_path="private-path")],
              summary={"quota_at_start": {"credits_left": 100}, "unresolved_query_ids": ["old"]})
    original = {p: p.read_bytes() for p in old.rglob("*") if p.is_file()}
    info = cli("init", "--parent", tmp_path, "--name", "LNA", "--baseline", old)
    new = Path(info["workspace"])
    assert old != new and info["known_publications"] == 1
    data = new / output.DATA_DIR
    assert list(data.iterdir()) == [data / history.FILE]
    saved = (data / history.FILE).read_text("utf-8")
    assert not any(key in saved for key in ("DO_NOT_COPY", "private-path", "credits_left"))
    assert read(data / history.FILE)["unresolved_query_ids"] == ["old"]
    put(data / "papers.json", {"papers": [conference, journal, sample["papers"][2]],
                               "version_relations": sample["version_relations"][:1]})
    result = cli("render", "--workspace", new)
    assert result["retained_papers"] == 2
    report = read(data / "report-data.json")
    assert report["changes"]["counts"]["version"] == report["changes"]["counts"]["new"] == 1
    assert report["papers"][0]["publication_change"] == "version"
    assert report["papers"][0]["versions"][0]["publication_change"] == "known"
    for key in ["markdown", "html"]:
        view = Path(result[key]).read_text("utf-8")
        assert "新增关联版本" in view and "新增收录" in view
        assert "此前已收录" in view and "本轮检索已完成" not in view
    assert all(p.read_bytes() == content for p, content in original.items())
    assert len(history.snapshot(data)["publications"]) == 3


def test_history_never_turns_title_overlap_into_a_version(tmp_path, sample):
    official = sample["papers"][0]
    preprint = {"doi": official["doi"], "title": "An older manuscript", "venue": "arXiv"}
    old = run(tmp_path, "old", [preprint, sample["papers"][3]])
    saved = history.snapshot(old / output.DATA_DIR)
    different = dict(sample["papers"][3], doi="10.1109/other")
    papers = [official, different, sample["papers"][3], sample["papers"][5]]
    union = {"papers": [dict(p, retrievals=[{"query_id": "wide"}]) for p in papers],
             "searches": [{"query_id": "wide", "status": "completed"}]}
    new = run(tmp_path, "new", papers, old)
    data = new / output.DATA_DIR
    result = search_feedback.build_feedback(union, {}, data_dir=data)
    assert result["update"] == {"formal": [1], "verify": [2], "known": [3], "new": [4], "excluded": []}
    assert result["screen_order"] == [1, 2, 3, 4]
    assert read(data / "report-data.json")["changes"]["counts"]["version"] == 0
    assert history.History(saved).classify(dict(official, publication_evidence=[])) == "verify"


def test_exclusions_and_old_versions_survive_an_intermediate_empty_run(tmp_path, sample):
    pair = sample["papers"][:2]
    old = run(tmp_path, "old", pair, version_relations=sample["version_relations"][:1])
    output.exclude_publication(old, pair[0]["doi"], "not in scope")
    mid = run(tmp_path, "intermediate", [], old)
    new = run(tmp_path, "new", pair[1:], mid)
    assert not read(new / output.DATA_DIR / "report-data.json")["papers"]
    with pytest.raises(ValueError):
        output.init_workspace(tmp_path, "new", resume=True, baseline=old)
    with pytest.raises(ValueError):
        output.init_workspace(old, "nested", baseline=old)
    with pytest.raises(ValueError):
        output.init_workspace(tmp_path, "bad", baseline=tmp_path / "missing")


def test_version_leads_are_not_relations(sample):
    seeds = sample["papers"][::2]
    pairs = versions.suggest_versions(seeds, sample["papers"])
    assert len(pairs) == 2
    assert {p["seed_doi"] for p in pairs} == {versions.normalize_doi(p["doi"]) for p in seeds[:2]}
    assert not versions.confirmed_relations(pairs)
    assert not versions.suggest_versions(seeds, sample["papers"], sample["version_relations"])


def test_reference_resolves_existing_candidate_then_avoids_repeat_lookup(tmp_path, sample):
    seed, target = sample["papers"][2], sample["papers"][4]
    path = run(tmp_path, "leads", [seed], gap_sources=sample["gap_sources"])
    data = path / output.DATA_DIR
    def hints():
        workflow.review_workspace(data)
        return read(data / "review-next.json")["reference_hints"]
    lead, = hints()
    assert lead["selector"]["exact_titles"] and lead["evidence"]["location"]
    put(data / "queries.json", {"queries": [{"id": "lookup", **lead["selector"]}], "library_only": True})
    put(data / "union.json", {"papers": [], "searches": [{"query_id": "lookup", "status": "completed",
                                                           "identity_lookup": True, "result_count": 0}]})
    assert not hints()  # A library-only search has no eligible anchor yet.
    curated = read(data / "papers.json")
    curated["papers"][0].update(source_in_current_corpus=True, origin="chipseeker_remote_api")
    put(data / "papers.json", curated)
    previous, = hints()
    assert previous["status"] == "inspect_identity_check" and "selector" not in previous
    put(data / "union.json", {"papers": [dict(target, source_in_current_corpus=True, origin="chipseeker_remote_api")]})
    matched, = hints()
    assert matched["status"] == "screen_existing" and matched["union_indices"] == [1]
    assert len(read(data / "papers.json")["papers"]) == 1


def test_query_yield_does_not_count_metadata_or_versions_twice(tmp_path, sample):
    papers = sample["papers"][:3]
    ws = run(tmp_path, "audit", papers, version_relations=sample["version_relations"][:1])
    data = ws / output.DATA_DIR
    rows = [dict(p, retrievals=[{"query_id": q, "rank": 10}], keywords=["Matching network"])
            for p, q in zip(papers, ["a", "b", "b"])]
    rows.append({"doi": "10.9999/new", "retrievals": [{"query_id": "a", "rank": 1}]})
    put(data / "union.json", {"papers": rows, "searches": [
        {"query_id": "a", "status": "completed", "top_k": 10},
        {"query_id": "b", "status": "completed", "top_k": 10},
        {"query_id": "m", "status": "completed", "purpose": "metadata"}]})
    workflow.review_workspace(data)
    plan = read(data / "review-next.json")
    a, b = plan["query_yield"]
    assert a["not_screened"] == 1 and a["new_in_plan_order"] == 1
    assert b["qualified_tail_works"] == 2 and b["new_in_plan_order"] == 1
    assert plan["keyword_leads"][0]["works"] == 2


def test_publisher_label_is_text_not_html(tmp_path):
    model = output.normalize_report({"papers": [{"title": "A", "doi_link": "https://example.org/p",
        "doi": "10.1234/<i>unsafe</i>"}]}, tmp_path)
    document = output.render_html(model)
    assert "<i>unsafe</i>" not in document and "&lt;i&gt;unsafe" in document


def test_rerender_incremental_keeps_existing_library_only_policy(tmp_path, sample):
    old = run(tmp_path, "old", [])
    current = output.init_workspace(tmp_path, "new", baseline=old)
    data = current / output.DATA_DIR
    external = dict(sample["papers"][0], source_in_current_corpus=False, origin="external")
    put(data / "papers.json", {"papers": [external], "review_policy": {"library_only": True}})
    output.render_workspace(current)
    put(data / "papers.json", {"papers": [external]})
    output.render_workspace(current, overwrite=True)
    report = read(data / "report-data.json")
    assert report["review_policy"]["library_only"] and report["papers"] == []


def test_hydration_replaces_only_matching_audit_rows():
    import review_policy
    a = {"title": "A differential amplifier", "year": 2024, "id": "1"}
    audit = review_policy.apply_review_policy({"papers": [a]})["screening_audit"]
    first = dict(a, doi="10.1234/one")
    second = dict(a, doi="10.1234/two")
    updated = dict(first, title="A differential amplifier with feedback", id="2")
    result = review_policy.apply_review_policy({"papers": [first, second, updated], "screening_audit": audit})
    assert [(row["doi"], row["title"]) for row in result["screening_audit"]] == [
        (second["doi"], second["title"]), (updated["doi"], updated["title"])]


def test_collect_rejects_bad_history_before_submitting(tmp_path, monkeypatch):
    import chipseeker_remote as remote
    put(tmp_path / history.FILE, {"schema": history.SCHEMA, "publications": []})
    put(tmp_path / "queries.json", {"queries": [{"id": "a", "query": "amplifier"}]})
    args = remote.build_parser().parse_args(["collect", "--query-spec", str(tmp_path / "queries.json"),
                                            "--output", str(tmp_path / "union.json")])
    monkeypatch.setattr(remote, "_run_entry", lambda *args: pytest.fail("unexpected submission"))
    with pytest.raises(ValueError, match="baseline"):
        remote.command_collect(args)


def test_planned_queries_and_recovered_transport_have_distinct_status(tmp_path):
    payload = {"papers": [], "summary": {"status": "partial", "unresolved_query_ids": ["lookup"]}}
    union = {"status": "completed", "summary": {"successful_queries": 1, "failed_queries": 0},
             "searches": [{"query_id": "lookup", "status": "completed"}]}
    put(tmp_path / "queries.json", {"queries": [{"id": "lookup"}, {"id": "split"}]})
    model = output.normalize_report(workflow.prepare_review(payload, tmp_path, union=union), tmp_path)
    assert model["partial"] and model["failures"] == 0 and (1, "未完成查询") in output.stat_items(model)
    union["searches"].append({"query_id": "split", "status": "completed"})
    union["summary"]["successful_queries"] = 2
    model = output.normalize_report(workflow.prepare_review(payload, tmp_path, union=union), tmp_path)
    assert not model["partial"]
    payload["summary"]["status"] = "partial_budget_limited"
    model = output.normalize_report(workflow.prepare_review(payload, tmp_path, union=union), tmp_path)
    assert model["partial"]
