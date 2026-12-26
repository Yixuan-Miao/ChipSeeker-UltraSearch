# Remote Query Plan

```json
{
  "schema": "chipseeker-agent-query-spec/v1",
  "scope": {
    "direction": "cryogenic InP amplifiers for qubit readout",
    "search_goal": "coverage",
    "title_facets": {
      "environment": ["cryogenic", "cryo", "4 K", "4K", "noise temperature"],
      "circuit": ["LNA", "LNAs", "amplifier", "amplifiers", "front end"]
    }
  },
  "defaults": {
    "years": "1800:2100",
    "abstract_chars": 0,
    "result_view": "titles",
    "top_k": 150
  },
  "queries": [
    {
      "id": "direct",
      "mode": "lite",
      "query": "cryogenic InP 4-8 GHz low-noise amplifier",
      "query_family": "direct-specification"
    },
    {
      "id": "readout",
      "mode": "lite",
      "query": "cryogenic low-noise front end for superconducting qubit readout",
      "query_family": "application-context"
    },
    {
      "id": "literal-inp-lna",
      "mode": "keyword",
      "all_terms": ["InP"],
      "any_terms": ["LNA", "low-noise amplifier"],
      "fields": ["title", "abstract", "keywords", "ieee_terms"],
      "query_family": "literal-circuit",
      "top_k": 200
    }
  ]
}
```

Modes: `lite`, `keyword`, `filtered_lite`. `filtered_lite` requires a semantic `query` plus structured selectors. Use `all_terms`, `any_terms`, `exact_titles`, `dois`, and `authors` for literal constraints. Query text in `keyword` mode uses the keyword engine's expression syntax; exact identities should use structured selectors instead.

`years` accepts `[START, END]` or `"START:END"` in the client. `top_k` is limited to 200 results per query. `venues` and `fields` are arrays. A `standard` response may include up to 6000 source-abstract characters per paper.

Use the user's year interval when specified. For broad discovery, set a wide interval explicitly as above to avoid the client's omitted-year fallback. The optional focused circuit-review profile uses the ten years preceding the search date for main-list discovery unless the user specifies another range. A venue or year discovery filter should not carry into an unrestricted identity check.

Give every query a unique ID. Use a new ID when its meaning changes. Append new queries to the same plan to preserve the union and checkpoints across rounds.

IDs must also differ ignoring case. Do not repeat the same retrieval under another ID or remove checkpoint IDs from a budgeted plan. Change local screening hints without changing requests. Lite accepts `must_have`, not structured selectors; use `filtered_lite` or `keyword` for selectors. Keep identity batches within 50 DOIs or 20 exact titles per request. A keyword query with exactly as many total matches as returned has no undisplayed tail.

Keep the plan at `TOPIC_WORKSPACE/检索数据/queries.json`, the union at `检索数据/union.json`, and the checkpoints at `检索数据/checkpoints/`. The requested output path is the parent of a new `芯寻_简练方向名` topic folder; initialize it with `scripts/research_output.py` as described in [reports.md](reports.md).

Store the agreed objective in `scope.search_goal`: `coverage`, `precision`, `balanced` (both or a bounded compromise), or `representative` (quick trial). Keep it on resume unless the user changes the objective. Record a compact `scope`, `search_map`, query `rationale` and observed `findings` as useful. These local fields are not sent to the API and do not change billing or choose a report admission profile. The reports show the recorded objective. See [search-strategy.md](search-strategy.md).

Omit `max_api_requests` unless the user specifies a hard request limit. It caps registered query IDs including pending, hydration and scope probes, even for unlimited accounts. Never derive it from a sample, shortlist length, batch size or balance. `collect` rejects an oversized plan before sending anything, but still runs every unfinished query in an allowed plan. Append only the next justified batch; preserve previous entries and checkpoints.

Set `purpose: discovery` (the default) for paper discovery and `purpose: metadata` for DOI/title abstract hydration. This field stays local: it does not change server retrieval or billing. Metadata lookups enrich the retained record but do not count as independent discovery evidence. Both kinds of successful requests cost one credit, even with zero results.

For identity hydration, batch up to 50 DOI values or 20 exact titles per request, within the 200-result cap. Verify selector semantics before combining unrelated literal constraints: `all_terms` are requirements, while `any_terms` are alternatives. Missing identity results may reflect filters, alternate metadata or absent indexing; they are not proof that a paper is fictitious.

The collector emits `papers`, `searches`, `summary`, `failed_queries`, `retry_query_ids`, and `quota`. Saved searches include effective bounds and an `identity_lookup` marker for Keyword DOI and exact-title selectors. A zero result means no visible record under those bounds, not a statement about the whole literature. Each paper retains its retrieval sources and ranking components. Screen the resulting metadata using the user's scope; failed queries do not establish literature coverage or absence.

The union is saved after every finished query. Partial runs set `status: partial` and exit with code 2 while preserving usable data. Progress appears on stderr; full paper metadata stays in the JSON file. Inspect `successful_discovery_queries`, `successful_metadata_queries`, `discovery_raw_results`, `metadata_raw_results` and `possibly_truncated` in addition to total counts.

Some responses identify one requested data rate in `target_rate_gbps` and classify the available title or abstract evidence in `rate_evidence`. When all completed discovery queries identify the same rate, the union places records reporting operation at that rate (`operating`) ahead of records citing it for comparison (`comparison`) within the classified positions. Unclassified and conflicting records retain their original positions. Semantic similarity and ranking scores remain available for inspection. These labels describe the retrieved metadata. Use the source paper to verify measurements and supported modes.

## Steering the next round

The collector writes `<output-stem>.feedback.json` for the agent. No additional API request is made. Replay a saved remote union or a local collector file with query IDs. Choose a separate output file.

```text
python scripts/search_feedback.py --union UNION --query-spec PLAN --output FEEDBACK
```

- `next_round.depth` describes effort (full, adaptive, representative or unconfirmed), not eligibility. Pair it with `search_goal`. Resolve `unfinished` IDs using existing checkpoints. Check `new_request_blockers` before appending remote IDs. `remaining_explicit_slots: null` means no explicit cap, not unlimited access.
- `quota_refreshed` marks a successful quota refresh at collection time. For remote searches, refresh after a cooldown, on resume or when indicated. Do not spend from a replayed snapshot. Distinguish pending reservations from exhausted credits. These checks do not block offline screening or independent permitted source checks.
- `next_round.inspect_tails` ranks unresolved capped discoveries for inspection, not automatic splitting. After screening, add `qualified_gain` (new eligible works), `tail_promising` (boolean) or `resolved` to the relevant `search_map` entry with its `query_ids`. Use separate entries when the evidence differs. Replay offline to reprioritize. Check missing branches even if no query was capped.
- `scope.title_facets` is optional. Use a short list of literal aliases within each group. A title must hit at least one phrase per group to get priority. Matching ignores case, punctuation boundaries and repeated spaces. Include singular, plural, joined and split variants when relevant. These hints stay local and can be revised during offline replay. They never filter the union, modify the original scores or change the request fingerprint.
- `screen_order` contains **one-based** positions in `papers` (local collector `results`). Read index `i` as `papers[i-1]`. Three turns favor unseen all-facet matches, then one takes the best unseen original result. Preserve operating-rate precedence in classified positions. Without facets this follows collection order. Every discovery appears once. Use the union from the same run. `keyword_only` and `all_facets` use the same positions.
- `first_pass` combines the first 20 screening positions and the first 20 original discoveries, without repeats. This is not an output or request limit. `first_pass_evidence` separates indexed local PDFs, abstracts and missing/truncated evidence. Check the indicated pages before assuming coverage; a link is not proof of reading. Replay the feedback CLI to refresh local matches.
- For a user-specified minimum **aggregate ADC** sample rate (e.g. 8 GS/s), add `"min_sample_rate_gsps": 8` inside `scope`, alongside the circuit and architecture facets. For this optional hint, prefer in-range titles among matches, then unknowns, then lower rates; without facets prioritize across all discoveries. `title_rate_hints` records numeric leads, never eligibility. Do not use for per-lane rates, tone frequency, symbol rates or a task without a stated floor. Unknowns and baseline turns remain in the queue.
- `unique` counts distinct papers within one query, `new_in_plan_order` counts additions after preceding completed discovery queries, and `exclusive` counts hits that no other completed discovery query found. `tail_sample` covers the final fifth of the requested rank range. Unknown ranks are omitted from tail and depth counts. `depth` pools distinct candidates at each per-query rank cutoff. These are signals for where to inspect, never precision or recall estimates. `unfinished` marks gaps.
- Keyword DOI and exact-title selectors are classified as metadata even if purpose is omitted. The full union preserves these records for direct lookups and hydration. Metadata-only records are outside the discovery ordering. Earlier collections without purpose or identity markers may require manual provenance review.
