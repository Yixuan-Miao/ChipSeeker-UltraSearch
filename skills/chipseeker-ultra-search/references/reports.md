# Research Folder and Paired Reports

The canonical layout lives in `assets/report.html` alongside `report.css` and `report.js`.
Provide structured data to the renderer; do not interpolate untrusted metadata into HTML.
Keep the layout consistent between agents and across topics. Open the generated report offline
and check its counts and source links against the curated list before delivery.

The user's path is the parent, not a dumping ground for individual result files. Create a short topic subfolder first. Keep only the two human reports and one AI-data folder at its top level:

```text
USER_PARENT/
  芯寻_<concise-topic>/
    结果报告.md
    结果报告.html
    检索数据/
      papers.json
      queries.json
      union.json
      quota.json
      checkpoints/
```

Use the user's actual research terms in the topic name. Summarize them naturally in Chinese or mixed Chinese/English. Do not invent a process or frequency. Chinese filenames are intentional interface labels; all operating instructions remain English. A new run gets a timestamp suffix if this name already exists; do not silently overwrite or merge distinct searches.

## Initialize and Search

`OUTPUT` below is `scripts/research_output.py` in this Skill; `CLIENT` is `scripts/chipseeker_remote.py`. Both use only the Python standard library.

```text
python OUTPUT init --parent USER_PARENT --name CONCISE_TOPIC
```

Use the returned workspace/data paths, not a guessed folder name. `init --resume` is only for explicitly continuing the existing topic run. Put the original research direction and search map inside `检索数据/queries.json`; do not add a separate project brief.

### Update a previous review

For a user-requested update on the same topic:

```text
python OUTPUT init --parent USER_PARENT --name TOPIC --baseline PREVIOUS_WORKSPACE
```

Pass the old topic folder, not an HTML file. Keep the new workspace outside it. Read `检索数据/search-baseline.json` for the previous report date (not proof of coverage), unresolved IDs, material gaps and retained identities across earlier updates. Start a new query plan and checkpoint directory. Never reuse prior billing caps, quotas, receipts or account credentials as current authorization. A follow-up under the same unfinished trial stays in its existing workspace.

Use a date overlap for online-first vs issue dates, a targeted check for earlier omissions, and the previous high-value gaps. The local `update` groups in feedback use one-based union positions; they do not remove results. DOI equivalence is not evidence that an arXiv source was formally imported. Verify uncertain identity collisions. Include both independently screened records and explicit relation evidence to display a confirmed new version. Only supply old records needed for that comparison or requested by the user. The report summarizes the current selection relative to earlier retained publications; "new" means newly included, not necessarily newly published. A paper absent from an incremental report was not necessarily withdrawn or excluded. Reuse the newest workspace as the next baseline.

```text
python CLIENT collect --query-spec WORKSPACE/检索数据/queries.json --checkpoint-dir WORKSPACE/检索数据/checkpoints --output WORKSPACE/检索数据/union.json --workers 3
```

## Curated Paper Data

New runs use schema v2 and default to `broad_discovery`. The optional `circuit_review` profile requires source-backed eligibility evidence as described in [circuit-review.md](circuit-review.md). Legacy v1 reports remain renderable. The renderer applies saved decisions and evidence checks; semantic contribution judgments remain the customer's agent's responsibility.

The collector's union is a candidate pool, **not** a reviewed reading list. The AI must screen it, hydrate plausible abstracts, rank retained papers and write `检索数据/papers.json`. The renderer does not perform semantic screening or invent missing reasons.

```json
{
  "schema": "ultrasearch-screened-papers/v2",
  "review_policy": {"profile": "broad_discovery", "max_results": 200},
  "generated_at": "YYYY-MM-DDTHH:MM:SS+00:00",
  "summary": {
    "research_direction": "the user's original direction",
    "status": "completed or partial",
    "successful_queries": 0,
    "failed_queries": 0,
    "pending_queries": 0,
    "unique_papers": 0,
    "unresolved_query_ids": [],
    "stopping_reason_zh": "Evidence-based stopping reason, not an absolute completeness claim.",
    "quota_at_start": {"credits_used": 0},
    "quota_at_finish": {"credits_used": 0, "credits_left": 0}
  },
  "report_summary_zh": "A short Chinese conclusion about the actual search result and its limits.",
  "report_notes_zh": ["Optional material scope or provenance notes."],
  "papers": [
    {
      "title": "Exact English paper title",
      "authors": ["Author"],
      "year": "2025",
      "venue": "Full venue name",
      "venue_name": "Venue abbreviation",
      "importance_stars": 5,
      "match_description_zh": "Precise type of relevance, without forcing categories",
      "why_keep_zh": "Short Chinese explanation of why this is worth reading.",
      "evidence_limit_zh": "What is and is not confirmed, when material.",
      "doi": "",
      "doi_link": "",
      "primary_source": "",
      "pdf_link": "",
      "open_pdf_link": "",
      "local_pdf_path": null,
      "abstract": "Retrieved source abstract; never fabricate one.",
      "abstract_kind": "source_abstract",
      "full_text_read": false,
      "origin": "chipseeker_remote_api",
      "source_in_current_corpus": true,
      "retrievals": []
    }
  ],
  "supplementary_reading": [],
  "screening_decisions": []
}
```

Keep all useful API metadata, evidence and screening decisions in this file even if the HTML does not display them. Unknown fields/metrics stay unknown. Mark externally verified papers with `origin: external_primary_source` and `source_in_current_corpus: false`; give a primary source. A discovered reference is not automatically an externally read full text.

For the user's own library, `~/.chipseeker/local-pdf-index` may contain an absolute path
to a UTF-8 JSONL manifest, or set `CHIPSEEKER_LOCAL_PDF_INDEX` to that manifest. This is opt-in;
never scan a user's drives. Run `python scripts/local_pdf_index.py --check PATH` offline on a union,
papers.json, or report-data.json before asking for files, including during a resume. A hit gives
a path, verified page range and proposed Markdown filename. For reading use only those pages.
In a user-facing chat show a clickable absolute local path and page numbers, plus the DOI.
Shared reports should not contain local paths; use a clean input and disable manifest lookup
with `CHIPSEEKER_LOCAL_PDF_INDEX=off` for such reports.

For an actual local PDF, set its absolute path or a path relative to the topic folder. The renderer links it only if that PDF exists. Never link guessed downloaded paths. For supplementary theses/reports, include `title`, `year`, `authors`, `source`, `pdf` and `why_keep_zh`, and do not count them as additional peer-reviewed demonstrations.

## Render and Check

The renderer also writes `report-data.json` and `publications.ris` inside the data folder. The structured data preserves policy decisions, exclusions, version evidence and gap receipts. Markdown and HTML display confirmed work groups with the journal first; RIS retains each publication DOI separately. On refresh, saved exclusions and verified relationships are reused from `report-data.json` even when newly fetched candidates omit them. Use the explicit exclusion command before regenerating a report:

```text
python OUTPUT exclude --workspace WORKSPACE --doi PUBLICATION_DOI --reason REASON
python OUTPUT render --workspace WORKSPACE --overwrite
```

The exclusion updates the source ledger. Regeneration still requires the existing overwrite check for human edits. Reinstatement requires deliberately removing the exclusion from both source and saved report ledgers.

Run the shipped sample without credentials, network, private paths, paper databases or third-party dependencies:

```text
python scripts/verify_circuit_review.py --parent OUTPUT_PARENT
```

This replays the public evidence fixture and generates a four-work, six-publication example, five audited counterexamples, both directions of the Heinz and Zeng version relationships, and title-based discovery from the Zeng thesis reference. Live publisher checks are independent of this regression.

```text
python OUTPUT render --workspace WORKSPACE
```

This writes `结果报告.md` and `结果报告.html` from the same curated paper list and evidence. The HTML includes offline search over titles/authors/abstracts, venue/priority/source filters, sort controls, source/PDF links and expandable source abstracts. The existing ChipSeeker logo from `assets/chipseeker_logo.jpg`, styling and scripts are embedded; opening the HTML directly is enough, even after copying it without the Skill assets. No app installation, CDN or dev server is needed.

Existing reports are protected by default. Use `--overwrite` only for an intended regeneration after checking for user edits; otherwise back up or incorporate those edits first. If the user deliberately edits the report, do not erase their work just to re-render.

Use `status: partial` whenever a budget, outage or time limit leaves material planned research unfinished, even when `failed_queries` is zero. Put the unresolved research branches and user-authorized limits in the summary/notes, separately from failed transport query IDs. Do not call a sparse but successfully screened direction a service failure. For a deliberately bounded trial, state its representative scope rather than implying exhaustive coverage.

Field names ending in `_zh` are fixed renderer keys. Fill their user-facing values in Chinese; do not translate or rename the keys. Preserve English publication titles and source abstracts. Explain uncertain or supporting matches individually without imposing fixed report categories.

`quota_at_start` and `quota_at_finish` are account-wide snapshots. Recharges affect available balance, while other sessions can change `credits_used`. Reconcile their difference with the run's completed request IDs, free checkpoint reuse and pending jobs. If the numbers cannot be attributed to this run, say so explicitly; do not describe a shared-account delta as an exact per-run invoice.

The renderer keeps this delta in a collapsed account note at the end. Lead with the findings, not accounting. Mention charges in the reply only when requested or material to the search. For unlimited access, do not present the preserved balance as a limit. Do not alter quota snapshots to force the numbers to agree.

Check retained-paper counts, partial status, visible links and mobile text wrapping. Do not claim that generating a prettier report performed new searches. Use an available browser tool for a focused interaction check when practical, not an elaborate visual-validation project.

When migrating an old flat run, move only the identified run files into the new topic folder's `检索数据/`. Preserve the previous report there as `原始报告.md`, then produce the paired reports. Leave unrelated files in the user's parent folder alone. Validate resolved paths before moving a directory and never overwrite a previous run.
