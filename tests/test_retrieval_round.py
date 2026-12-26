"""Offline regressions through the shipped collection and review interfaces."""
import json
from pathlib import Path
import sys
from types import SimpleNamespace

import pytest

SCRIPTS = Path(__file__).resolve().parents[1] / "skills/chipseeker-ultra-search/scripts"
sys.path.insert(0, str(SCRIPTS))
import chipseeker_remote as remote
import research_output as report
import review_policy as policy
import review_workflow as workflow
import search_feedback as feedback


def write(path, data):
    path.write_text(json.dumps(data), encoding="utf-8-sig")


def test_triage_keeps_unknowns_and_original_application_hits():
    titles = ["1-GS/s SAR ADC", "A receiver", "8 GS/s SAR ADC", "SAR ADC with 9 GHz input",
              "9000 MS/s SAR ADC", "A 16-Gb/s SAR ADC", "12 GS/s sub-ADC", "A 32 GS/s benchmark"]
    titles += [f"Paper {i}" for i in range(20)] + ["12GSps SAR ADC"]
    rows = [{"title": t, "retrievals": [{"query_id": "wide", "rank": i}]} for i, t in enumerate(titles, 1)]
    rows[1]["local_pdf"] = {"page_start": 8}
    rows[2].update(abstract="source", abstract_truncated=False)
    rows[4].update(abstract="incomplete", abstract_truncated=True)
    union = {"papers": rows, "searches": [{"query_id": "wide", "status": "completed"}]}
    result = feedback.build_feedback(union, {"scope": {"min_sample_rate_gsps": 8,
                                                       "title_facets": {"block": ["SAR ADC"]}}})
    assert result["screen_order"][:3] == [3, 5, 29]
    assert sorted(result["screen_order"]) == list(range(1, 30))
    assert {h["index"] for h in result["title_rate_hints"]} == {1, 3, 5, 29}
    assert set(range(1, 21)) <= set(result["first_pass"])
    buckets = result["first_pass_evidence"]
    assert buckets["local_pdf"] == [2] and buckets["abstract"] == [3]
    assert 5 in buckets["missing_or_truncated"]
    assert sum(map(len, buckets.values())) == len(result["first_pass"])


@pytest.mark.parametrize("title", ["8 GHz clock", "9 Gb/s receiver", "32 GBd CTLE",
                                    "16 GS/s and 8 GS/s", "10 GS/s per channel", "prior 32 GS/s ADC"])
def test_unrelated_or_ambiguous_rates_are_not_promoted(title):
    assert feedback._title_rate(title) is None


def test_strict_sampling_rate_and_categorical_evidence():
    source = [{"url": "https://example.org", "location": "Fig 2", "text": "measured"}]
    req = {"id": "speed", "unit": "GS/s", "gt": 1, "lt": 3}
    policy.resolve_policy({"requirements": [req]})
    for value, expected in [(1000, "not_met"), (1250, "met"), (3000, "not_met")]:
        fact = {"speed": {"evidence": source, "unit": "MS/s", "value": value}}
        assert policy.assess_requirements([req], fact)[0]["status"] == expected
    with pytest.raises(ValueError):
        policy.resolve_policy({"requirements": [{**req, "min": 2}]})
    assert policy.assess_requirements([{"id": "measured", "equals": True}],
        {"measured": {"evidence": source, "value": 1}})[0]["status"] == "unknown"


@pytest.mark.parametrize("second", [
    {"id": "other", "query": "SAR ADC", "query_family": "new"},
    {"id": "WIDE", "query": "PLL"},
    {"id": "bad", "query": "LNA", "all_terms": ["InP"]},
    {"id": "bad", "mode": "keyword", "dois": ["10.5555/p"] * 51},
])
def test_invalid_batches_stop_before_search(tmp_path, monkeypatch, second):
    path = tmp_path / "queries.json"
    write(path, {"queries": [{"id": "wide", "query": "SAR ADC"}, second]})
    monkeypatch.setattr(remote, "_run_entry", lambda *a: pytest.fail("unexpected submission"))
    with pytest.raises(ValueError):
        remote.command_collect(SimpleNamespace(query_spec=path, checkpoint_dir=None, output=tmp_path / "u.json"))


def test_budget_cannot_be_reset_by_replacing_plan(tmp_path, monkeypatch):
    write(tmp_path / "old.json", {"_request_fingerprint": "old"})
    path = tmp_path / "queries.json"
    write(path, {"max_api_requests": 1, "queries": [{"id": "fresh", "query": "LDO"}]})
    monkeypatch.setattr(remote, "_run_entry", lambda *a: pytest.fail("unexpected submission"))
    with pytest.raises(ValueError, match="omitted"):
        remote.command_collect(SimpleNamespace(query_spec=path, checkpoint_dir=tmp_path))


def test_budgeted_subset_replay_is_safe_with_separate_control_checkpoints(tmp_path, monkeypatch):
    config = {"base_url": "https://offline.invalid"}
    entry = {"id": "main", "query": "SAR ADC"}
    signature = remote._request_fingerprint(remote.normalize_request(entry), config)
    store = tmp_path / "cache"
    store.mkdir()
    write(store / "main.json", {"_request_fingerprint": signature, "status": "completed", "results": []})
    write(store / "control.json", {"_request_fingerprint": "control"})
    plan = tmp_path / "queries.json"
    write(plan, {"max_api_requests": 1, "queries": [entry]})
    monkeypatch.setattr(remote, "load_config", lambda: config)
    monkeypatch.setattr(remote, "remote_search", lambda *a, **kw: pytest.fail("replayed a charged request"))
    monkeypatch.setattr(remote, "api_request", lambda method, path: {"quota": {"credits_left": 4}})
    args = SimpleNamespace(query_spec=plan, output=tmp_path / "union.json", checkpoint_dir=store, workers=1, retries=0)
    assert remote.command_collect(args) == 0
    args.output = store / "main.json"
    with pytest.raises(ValueError, match="distinct"):
        remote.command_collect(args)


def test_keyword_exact_count_is_not_a_reason_to_split():
    entry = {"id": "kw", "mode": "keyword", "top_k": 1}
    response = {"_entry": entry, "matched_count": 1, "results": [{"title": "LNA"}]}
    union = remote.merge_responses([response], [entry])
    assert not feedback.build_feedback(union, {})["next_round"]["inspect_tails"]
    assert not policy.plan_gap_checks(queries=union["searches"])["checks"]
    response["matched_count"] = 2
    assert remote.merge_responses([response], [entry])["searches"][0]["possibly_truncated"]


def test_resume_preserves_unrun_ids_and_retires_screened_tails(tmp_path):
    workspace = report.init_workspace(tmp_path, "ADC")
    data = workspace / report.DATA_DIR
    write(data / "queries.json", {"queries": [{"id": "wide"}, {"id": "tail"}],
          "search_map": [{"query_ids": ["wide"], "qualified_gain": 0, "tail_promising": False}]})
    query = {"query_id": "wide", "top_k": 2, "result_count": 2, "status": "completed"}
    union = {"status": "completed", "searches": [query], "summary": {"failed_queries": 0}}
    write(data / "union.json", union)
    write(data / "papers.json", {"papers": [], "review_policy": {},
          "summary": {"unresolved_query_ids": ["wide"], "status": "running"}})
    assert not workflow.review_workspace(data)["checks"]
    assert report.render_workspace(workspace)["partial"]
    assert "尚未执行 1 项查询：tail" in (workspace / report.HTML_NAME).read_text("utf-8")
    union["searches"].append({"query_id": "tail", "status": "completed", "result_count": 0})
    write(data / "union.json", union)
    assert not report.render_workspace(workspace, overwrite=True)["partial"]


def test_library_only_also_applies_to_saved_versions_and_external_leads(tmp_path):
    payload = json.loads((SCRIPTS.parent / "examples/circuit-review.json").read_text("utf-8"))
    relation = next(item for item in payload["version_relations"] if item["status"] == "confirmed")
    payload["papers"] = [p for p in payload["papers"] if p["doi"] in {relation["from_doi"], relation["to_doi"]}]
    payload["papers"][0]["source_in_current_corpus"] = False
    payload["papers"][1].update(origin="chipseeker_remote_api", source_in_current_corpus=True)
    payload["review_policy"] = {"library_only": True, "attach_out_of_scope_versions": True}
    payload["reference_leads"] = [{"lead_id": "outside"}]
    payload["supplementary_reading"] = [{"title": "External", "source_in_current_corpus": False}]
    model = report.normalize_report(payload, tmp_path)
    assert len(model["papers"]) == 1 and not model["papers"][0]["_versions"]
    assert not model["review_policy"]["external_check"]
    assert not model["supplements"]
    assert model["gap_check_plan"]["skipped_checks"]


def test_unavailable_is_not_an_empty_result_or_a_tested_branch(tmp_path):
    payload = {"papers": [], "review_policy": {}, "searches": [{"query_id": "q1", "status": "failed"}],
               "research_branches": [{"branch_id": "circuit", "query_ids": ["q1"]}],
               "source_checks": [{"source_id": "specialist", "strong_topic_match": True}],
               "gap_checks": {"key": {"cache_key": "formal-source:specialist", "status": "source_unavailable"}}}
    model = report.normalize_report(payload, tmp_path)
    assert model["partial"]
    assert model["gap_check_plan"]["branch_observations"][0]["status"] == "not_run"
    for text in (report.render_html(model), report.render_markdown(model)):
        assert "specialist（来源暂不可用）" in text
        assert "q1（查询失败）" in text


def test_structured_version_links_match_report_and_expire_with_the_file(tmp_path, monkeypatch):
    raw = json.loads((SCRIPTS.parent / "examples/circuit-review.json").read_text("utf-8"))
    relation = next(r for r in raw["version_relations"] if r["status"] == "confirmed")
    papers = [p for p in raw["papers"] if p["doi"] in {relation["from_doi"], relation["to_doi"]}]
    workspace = report.init_workspace(tmp_path, "Versions")
    data = workspace / report.DATA_DIR
    write(data / "papers.json", {"papers": papers, "version_relations": [relation], "review_policy": {}})
    pdf = tmp_path / "digest.pdf"
    pdf.write_bytes(b"%PDF-1.4")
    index = tmp_path / "index.jsonl"
    records = [{"id": p["doi"], "title": p["title"], "year": p.get("year"), "file": pdf.name,
                "match": "digest", "page_start": n, "page_end": n + 1, "size": pdf.stat().st_size,
                "mtime_ns": pdf.stat().st_mtime_ns} for n, p in zip((2, 8), papers)]
    index.write_text("\n".join(map(json.dumps, records)), encoding="utf-8")
    monkeypatch.setenv("CHIPSEEKER_LOCAL_PDF_INDEX", str(index))
    assert report.render_workspace(workspace)["local_pdfs"] == 2
    saved = json.loads((data / "report-data.json").read_text(encoding="utf-8"))
    work, = saved["papers"]
    version, = work["versions"]
    assert {p["local_pdf"]["page_start"] for p in (work, version)} == {2, 8}
    assert version["local_pdf"]["uri"] in (workspace / report.HTML_NAME).read_text(encoding="utf-8")
    pdf.write_bytes(b"changed")
    assert report.render_workspace(workspace, overwrite=True)["local_pdfs"] == 0
