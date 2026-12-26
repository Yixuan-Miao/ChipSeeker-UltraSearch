import json
from pathlib import Path
import sys

import pytest

SCRIPTS = Path(__file__).resolve().parents[1] / "skills/chipseeker-ultra-search/scripts"
sys.path.insert(0, str(SCRIPTS))
import local_pdf_index as manifest
import chipseeker_remote as client
import research_output as renderer


@pytest.fixture
def library(tmp_path, monkeypatch):
    pdf = tmp_path / "合订本 #2.pdf"
    pdf.write_bytes(b"%PDF-1.4")
    record = {"id": "10.1109/jssc.2022.1234", "title": "A specific amplifier for high speed transceivers",
              "venue": "JSSC", "year": 2022, "file": pdf.name, "match": "issue_doi",
              "page_start": 28, "page_end": 40, "size": pdf.stat().st_size, "mtime_ns": pdf.stat().st_mtime_ns}
    index = tmp_path / "index.jsonl"
    index.write_text(json.dumps(record) + "\n", encoding="utf-8")
    monkeypatch.setenv("CHIPSEEKER_LOCAL_PDF_INDEX", str(index))
    return pdf, {"title": record["title"], "doi": record["id"].upper(), "year": 2022, "venue": "JSSC",
                 "pdf_link": "https://example.org/paper.pdf"}


def test_local_search_and_collection_only_enrich_finished_output(library, tmp_path, monkeypatch):
    pdf, row = library
    calls = []
    def retrieve(payload, *args, **kwargs):
        calls.append(payload)
        return {"results": [dict(row)], "result_count": 1}
    monkeypatch.setattr(client, "remote_search", retrieve)
    monkeypatch.setattr(client, "api_request", lambda *a, **k: {"quota": {"credits_left": 3}})
    query = tmp_path / "queries.json"
    query.write_text(json.dumps({"queries": [{"id": "q1", "query": "amplifier"}]}))
    result = tmp_path / "single.json"
    parser = client.build_parser()
    client.command_search(parser.parse_args(["search", "--query", "amplifier", "--output", str(result)]))
    assert json.loads(result.read_text("utf-8"))["results"][0]["local_pdf_path"] == str(pdf)
    union = tmp_path / "union.json"
    checkpoints = tmp_path / "checkpoints"
    args = parser.parse_args(["collect", "--query-spec", str(query), "--output", str(union),
                              "--checkpoint-dir", str(checkpoints)])
    monkeypatch.setattr(client, "load_config", lambda: {"email": "test@example.org", "base_url": "https://example.org"})
    assert client.command_collect(args) == 0
    data = json.loads(union.read_text("utf-8"))
    assert data["papers"][0]["local_pdf"]["page_start"] == 28
    assert data["local_pdf_summary"] == {"matched": 1, "checked": 1}
    assert "local_pdf" not in json.dumps(calls)
    assert all("local_pdf" not in path.read_text("utf-8") for path in checkpoints.glob("*.json"))
    pdf.unlink()
    assert client.command_collect(args) == 0
    assert len(calls) == 2
    assert json.loads(union.read_text("utf-8"))["local_pdf_summary"]["matched"] == 0


def test_render_rechecks_doi_even_if_curation_dropped_paths(library, tmp_path):
    pdf, paper = library
    workspace = renderer.init_workspace(tmp_path, "ADC")
    source = workspace / renderer.DATA_DIR / "papers.json"
    source.write_text(json.dumps({"papers": [paper]}))
    assert renderer.render_workspace(workspace)["local_pdfs"] == 1
    link = pdf.as_uri() + "#page=28"
    for name in (renderer.HTML_NAME, renderer.MD_NAME):
        document = (workspace / name).read_text(encoding="utf-8")
        assert "第 28–40 页" in document
        assert document.index(link) < document.index(paper["pdf_link"])
    data = json.loads((source.parent / "report-data.json").read_text("utf-8"))
    assert data["papers"][0]["local_pdf"]["page_end"] == 40
    pdf.write_bytes(b"new file")
    assert link not in renderer.render_html(renderer.normalize_report(data, workspace))


def test_offline_check_distinguishes_no_index_wrong_doi_and_title_match(library):
    _, paper = library
    item = dict(paper, versions=[dict(paper, doi="10.1109/other")])
    assert manifest.check([item], None)["records"][0]["status"] == "index_unavailable"
    index = manifest.local_index()
    rows = manifest.check({"results": [item]}, index)["records"]
    assert [r["status"] for r in rows] == ["matched", "unresolved"]
    assert index.lookup(dict(paper, doi="", doi_link="https://doi.org/" + paper["doi"]))
    assert index.lookup(dict(paper, doi="", venue="ISSCC")) is None
    assert index.lookup(dict(paper, doi=""))
