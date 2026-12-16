"""Offline checks shared by the independent package and the source tree."""
import copy
import importlib.util
import json
from pathlib import Path
from types import SimpleNamespace

import pytest

BASE = Path(__file__).resolve().parents[1]
SCRIPTS = next((BASE / root / "chipseeker-ultra-search" / "scripts"
                for root in ("agent_skills", "skills")
                if (BASE / root / "chipseeker-ultra-search").is_dir()))


def _script(name):
    spec = importlib.util.spec_from_file_location(name, SCRIPTS / (name + ".py"))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


remote = _script("chipseeker_remote")
feedback = _script("search_feedback")
coverage = _script("coverage_check")
FACETS = {"scope": {"title_facets": {"circuit": ["TIA", "transimpedance amplifier"],
                                     "use": ["optical", "photon"]}}}


def hit(qid, rank):
    return {"query_id": qid, "rank": rank, "purpose": "discovery"}


def paper(title, *hits):
    return {"title": title, "year": 2026, "retrievals": list(hits)}


def fixture():
    return {
        "searches": [
            dict(query_id="sem", mode="lite", status="completed", top_k=5, result_count=5),
            dict(query_id="kw", mode="keyword", status="completed", top_k=4, result_count=4),
            dict(query_id="known", status="completed", identity_lookup=True),
            dict(query_id="abstract", status="completed", purpose="metadata"),
            dict(query_id="retry", status="failed"),
            dict(query_id="wait", status="pending"),
        ],
        "papers": [
            paper("Partial optical link", hit("sem", 1)),
            paper("Receiver with implicit front end", hit("sem", 2)),
            paper("Optical TIA", hit("sem", 3), hit("kw", 1)),
            paper("Optical Transimpedance-Amplifier", hit("sem", 4), hit("kw", 2)),
            paper("Optical ＴＩＡ", hit("kw", 3)),
            paper("TIA for photon sensing", hit("kw", 4)),
            paper("Unknown", hit("sem", 5), hit("abstract", 1)),
            paper("TIA optical", hit("known", 1)),
            paper("TIA optical", hit("abstract", 2)),
        ],
    }


def test_priority_preserves_unseen_candidates_and_query_diagnostics():
    union = fixture()
    saved = copy.deepcopy(union)
    view = feedback.build_feedback(union, FACETS)
    assert view["screen_order"] == [3, 4, 5, 1, 6, 2, 7]
    assert view["all_facets"] == [3, 4, 5, 6]
    assert view["keyword_only"] == [5, 6]
    assert view["excluded_from_discovery"] == [8, 9]
    assert view["unfinished"] == {"retry": "failed", "wait": "pending"}
    assert view["queries"][0]["exclusive"] == 3
    assert view["queries"][0]["tail_exclusive"] == 1
    assert view["queries"][1]["new_in_plan_order"] == 2
    assert view["queries"][1]["tail_all_facets"] == 1
    assert view["depth"]["20"] == 7
    assert feedback.build_feedback(union, {})["screen_order"] == list(range(1, 8))
    assert union == saved


@pytest.mark.parametrize("quota,refreshed,depth,blockers", [
    ({"unlimited": True, "credits_left": 0}, True, "full", []),
    ({"unlimited": True, "credits_left": 489}, True, "full", []),
    ({"unlimited": False, "credits_left": 489}, True, "adaptive", []),
    ({"unlimited": False, "credits_left": 0}, True, "adaptive", ["credits_exhausted"]),
    ({"credits_left": 0, "credits_reserved": 1}, True, "adaptive", ["wait_for_reserved"]),
    ({"unlimited": True}, False, "unconfirmed", ["refresh_quota"]),
])
def test_depth_is_not_eligibility_or_a_fixed_query_allowance(quota, refreshed, depth, blockers):
    union = dict(fixture(), quota=quota, quota_refreshed=refreshed)
    plan = {"scope": {"search_goal": "precision"}, "queries": [{"id": str(i)} for i in range(24)]}
    advice = feedback.build_feedback(union, plan)["next_round"]
    assert advice["search_goal"] == "precision" and advice["depth"] == depth
    assert advice["remaining_explicit_slots"] is None
    assert advice["new_request_blockers"] == blockers


def test_explicit_limits_and_trials_win_even_with_unlimited_access():
    union = dict(fixture(), quota={"unlimited": True}, quota_refreshed=True)
    plan = {"scope": {"search_goal": "representative"}, "max_api_requests": 6,
            "queries": [{"id": q["query_id"]} for q in union["searches"]]}
    view = feedback.build_feedback(union, plan)
    assert view["next_round"]["depth"] == "representative"
    assert view["next_round"]["new_request_blockers"] == ["explicit_request_limit"]
    assert view["next_round"]["remaining_explicit_slots"] == 0
    assert view["unfinished"] == {"retry": "failed", "wait": "pending"}


def test_screened_evidence_can_change_which_tail_to_check_without_new_requests():
    union = fixture()
    order = feedback.build_feedback(union, FACETS)["next_round"]["inspect_tails"]
    assert [item["query_id"] for item in order] == ["kw", "sem"]
    notes = [{"query_ids": ["sem"], "qualified_gain": 0, "tail_promising": True},
             {"query_ids": ["kw"], "qualified_gain": 1}]
    plan = dict(FACETS, search_map=notes)
    assert feedback.build_feedback(union, plan)["next_round"]["inspect_tails"] == [
        {"query_id": "sem", "reason": "promising_tail"}, {"query_id": "kw", "reason": "qualified_gain"}]
    notes[0]["tail_promising"] = False
    notes[1]["resolved"] = True
    assert not feedback.build_feedback(union, plan)["next_round"]["inspect_tails"]


def test_local_results_and_rate_precedence():
    union = fixture()
    rows = union["results"] = union.pop("papers")
    rows[0]["rate_evidence"] = "operating"
    rows[2]["rate_evidence"] = "comparison"
    union["searches"][3].update(purpose="discovery", query_role="metadata")
    assert feedback.build_feedback(union, FACETS)["screen_order"] == [1, 4, 5, 3, 6, 2, 7]


def test_metadata_and_duplicate_ranks_never_inflate_discovery():
    union = fixture()
    rows = union["papers"]
    rows[0]["retrievals"].extend([hit("sem", 4), hit("sem", None)])
    rows[6]["retrievals"][0]["rank"] = None
    view = feedback.build_feedback(union, FACETS)
    assert view["queries"][0]["unique"] == 5
    assert view["queries"][0]["unknown_rank"] == 1
    assert view["depth"]["200"] == 6
    assert coverage.audit([rows[0]], rows)["records"][0]["ranks"] == {"sem": 1}


@pytest.mark.parametrize("bad", ["TIA", {"term": []}, {"term": ["---"]}, {"term": "TIA"}])
def test_invalid_facets_rejected_before_network(tmp_path, monkeypatch, bad):
    plan = tmp_path / "plan.json"
    plan.write_text(json.dumps({"scope": {"title_facets": bad}, "queries": [{"id": "test"}]}))
    monkeypatch.setattr(remote, "_run_entry", lambda *args: pytest.fail("no requests"))
    with pytest.raises(ValueError, match="facet"):
        remote.command_collect(SimpleNamespace(query_spec=plan))


def test_collector_generates_feedback_without_changing_request(tmp_path, monkeypatch):
    plan = tmp_path / "plan.json"
    plan.write_text(json.dumps({**FACETS, "coverage_profile": "cryogenic_amplifiers", "queries": [
        {"id": "search", "query": "optics"},
        {"id": "check", "mode": "keyword", "exact_titles": ["An optical TIA"]},
    ]}), encoding="utf-8-sig")
    calls = []

    def retrieve(request, **kwargs):
        assert "title_facets" not in request and "scope" not in request
        calls.append(request)
        title = "An optical TIA" if request["mode"] == "keyword" else "Optical receiver"
        return {"status": "completed", "results": [{"title": title, "rank": 1}], "result_count": 1}

    monkeypatch.setattr(remote, "remote_search", retrieve)
    monkeypatch.setattr(remote, "load_config", lambda: {"base_url": "https://test.invalid"})
    monkeypatch.setattr(remote, "api_request", lambda *a, **kw: {"quota": {"unlimited": True, "credits_left": 0}})
    args = SimpleNamespace(query_spec=plan, workers=1, checkpoint_dir=tmp_path / "cache",
                           retries=0, output=tmp_path / "union.json")
    assert remote.command_collect(args) == 0
    assert len(calls) == 2
    union = json.loads(args.output.read_text("utf8"))
    assert union["summary"]["successful_metadata_queries"] == 1
    view = json.loads((tmp_path / "union.feedback.json").read_text("utf8"))
    assert view["discovery_count"] == 1 and view["all_facets"] == []
    assert view["next_round"]["depth"] == "full"
    assert not view["next_round"]["new_request_blockers"]
    assert (tmp_path / "union.coverage.json").exists()
    plan.write_text(json.dumps({**json.loads(plan.read_text("utf-8-sig")),
                                "scope": {"title_facets": {"block": ["receiver"]}}}))
    monkeypatch.setattr(remote, "api_request", lambda *a, **kw: {})
    assert remote.command_collect(args) == 0 and len(calls) == 2
    replay = json.loads((tmp_path / "union.feedback.json").read_text("utf8"))
    assert replay["all_facets"]
    assert replay["next_round"]["new_request_blockers"] == ["refresh_quota"]


def test_possible_versions_are_review_only():
    ref = {"title": "A C-band cryogenic gallium arsenide low noise amplifier for sensors",
           "year": 2025, "doi": "10.example/journal"}
    variant = {"title": "C band cryogenic GaAs MMIC low-noise amplifier for sensors",
               "year": "2024", "retrievals": [hit("q", 4)]}
    records = [variant, dict(variant, year=2018), dict(variant, title="A cryogenic amplifier")]
    report = coverage.audit([ref], records)
    assert report["counts"]["missing"] == 1 and report["references_with_version_leads"] == 1
    assert [p["year"] for p in report["review_queue"][0]["possible_versions"]] == ["2024"]
    assert not coverage.same({"title": "Optical TIA"}, {"title": "Optical TIA"})


def test_offline_audit_does_not_credit_older_identity_lookups(tmp_path):
    union = fixture()
    source = tmp_path / "history.json"
    source.write_text(json.dumps(union), encoding="utf8")
    audit = coverage.audit([union["papers"][7]], coverage.load(source))
    assert audit["counts"]["metadata_only"] == 1
    assert audit["counts"]["discovery"] == 0
