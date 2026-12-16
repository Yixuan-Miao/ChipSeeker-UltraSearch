# Knowledge-Guided Adaptive Search

## Confirm the Search Goal

The agent, not the API, owns clarification. Use the full conversation and saved plan on resume. Resolve material ambiguity before spending credits.

| Request | What to do |
|---|---|
| "Find as many cryogenic LNAs as possible, across all bands" | Start coverage mode; divide the scope into branches instead of asking the user to choose one band. |
| "Find ten papers closest to a low-power SAR ADC for neural recording" | Start precision mode. Ask about a metric only if it changes eligibility. Do not infer a recency or venue limit. |
| "Pulsed cryogenic LNAs for qubit readout" | The topic is actionable but the objective is unclear. Ask whether to cover the direction broadly or return only the closest matches. |
| "ADC" | First ask whether to map the literature or select close designs. Use the answer to decide which architecture, application or mechanism to clarify. |
| "Find this DOI", "connect my account", or an unchanged resume | Do the requested operation without reopening scope. |

Ask one decision-changing question at a time. If the user wants both, search for coverage and list the closest papers first. If they explicitly want no questions and the objective is unclear, state a bounded balanced assumption. For a quick trial use representative sampling. Do not turn a requested survey into a trial because the topic is broad.

Example dialogue paths, not mandatory questionnaires:

- "ADC" -> "Would you like a broad literature map or a few designs closest to yours?" -> "Find everything" -> "Across ADC architectures, or everything on one problem such as interleaving skew or capacitor mismatch?" -> "Skew" -> "Only background calibration during conversion, or foreground methods too?" Stop when the answer no longer changes the plan. If they chose all ADCs, map architecture families rather than asking about skew.
- "Pick the closest PLLs for a low-jitter clock" already says precision. Ask which clocks and whether the jitter integration interval is a hard comparison condition. If the user just wants architectural inspiration, avoid imposing an integration interval.
- "All capacitorless LDO transient enhancement circuits, measured silicon only" needs no interview unless a real ambiguity arises. If retrieved designs split into on-chip capacitance and a small external capacitor, ask about borderline cases only if the stated definition leaves room. Do not relax an explicit exclusion.
- On a follow-up, use the actual result: "Several strong CTLEs are independently measured inside receivers. Include those or only standalone equalizers?" Do not reopen the settled goal or ask the user to design the query list.

Prefer clarification over speculative paid probes. If the user explicitly requests a probe before choosing, save it as a discovery query with a scope-probe rationale. The number returned is not a reliable measure of topic breadth.

Start both modes with ChipSeeker, then supplement material gaps with verified primary-source or citation checks unless the user requests library-only search. For coverage, test distinct branches and meaningful splits of capped queries; reserve room to read abstracts and follow strong leads. For precision, focus on the closest candidates and report fewer rather than pad the shortlist. User-supplied references are leads, not an exhaustive catalog or proof of independent discovery.

## Interpret the Research Problem

UltraSearch replaces the user's incomplete keyword planning with the user's AI's domain understanding. The goal is high-recall, precise paper discovery, not merely running a query list. The AI chooses, revises and retires queries; ChipSeeker does not decide the overall research strategy.

Expand the user's intent into distinct facets where useful:

- Circuit/system and embedded forms: LNA, receiver, readout front end, readout IC or SoC.
- Physical mechanism or implementation: transistor bias, supply gating, feedback, matching, switching, bias network, heterogeneous integration.
- Problem/metric: noise, power, recovery, start-up, settling, stability, thermal load, interference or backaction.
- Operating context: temperature, frequency, technology, timing and application. Do not assume an unspecified material or band is a hard constraint.
- Vocabulary: expanded names, acronyms, hyphenation, older terms and terminology used by adjacent communities.
- Measurement evidence and likely precursors, when they bear directly on the user's target.

Do not require every desired property in every query. Overloaded descriptions can bury a relevant paper that uses different language. Alternate precise intent queries with broader mechanism/application queries. If broadening a mandatory property for discovery, retain only papers meeting it or clearly label why a supporting paper is useful.

Resolve consequential polysemy before spending on expansion: a block name, acronym or application term can denote different architectures or communities. Use the user's context and retrieved evidence, not the first plausible expansion. A focused request does not need an interview merely because some numerical specifications are unstated.

Choose explicit date and venue filters consistent with the user's scope. The client's historical year default starts at 2000; it is not a user exclusion of earlier work. Widen it when foundational or predecessor literature may matter. For identity verification, avoid retaining discovery-only venue/year/technology restrictions that could hide the very record being checked.

## Layout, Observe, Expand

Start with the smallest batch that tests distinct likely interpretations. Pair a direct semantic probe with an independent terminology or mechanism probe when useful. Let the observed matches and misses determine the next batch. Exact-paper lookup does not require such a broad opening. Several queries differing only in word order count as one angle, not an intelligently covered direction.

Keep the search map inside `检索数据/queries.json`, for example:

```json
{
  "scope": {
    "direction": "the user's original words",
    "search_goal": "coverage",
    "required": ["actual mandatory constraints"],
    "preferences": ["soft preferences"],
    "open_leads": ["specific unsolved terminology or evidence gaps"]
  },
  "search_map": [
    {
      "facet": "bias switching and recovery",
      "rationale": "Recover papers not explicitly calling the circuit pulsed.",
      "query_ids": ["bias-recovery"],
      "findings": "Short evidence-based note after the round."
    }
  ],
  "queries": [
    {
      "id": "bias-recovery",
      "mode": "lite",
      "query": "fast settling switched bias cryogenic low-noise amplifier",
      "query_family": "bias-recovery",
      "rationale": "Tests turn-on behavior rather than repeating the application phrase."
    }
  ]
}
```

After each useful round:

1. Read the [offline search feedback](query-spec.md). Screen titles in the suggested order and inspect the exclusive hits of each branch. Sample plausible misses outside the title facets. Record which new papers actually meet the request separately from raw candidate counts.
2. Hydrate selected abstracts in batches with `purpose: metadata`. Inspect source abstract quality and truncation; do not equate a missing abstract with irrelevance.
3. Extract newly observed search terms, circuit mechanisms, limiting phenomena, application roles and authors. A useful unexpected hit should influence the next round.
4. Follow unresolved leads with new Lite angles; use Keyword for precise identities, authors or vocabulary. Track new retained papers after deduplication, not raw result count.
5. Revisit a narrow initial interpretation when a broader query returns genuinely useful papers; do not silently relax hard constraints.

Keep a small branch record: retrieval question, tested query IDs, new useful evidence, unresolved lead, and next action or reason to stop. A branch marked tested is not necessarily resolved. Prefer the next query that could expose a distinct missing mechanism or correct a plausible misunderstanding. Skip variants that merely reshuffle the same terms without testing another question.

Do not preload speculative follow-ups. The collector runs all unfinished entries in the executable plan. Add only the next justified batch. Under a hard limit, account for pending requests and reserve room for abstract hydration. Batch compatible DOI lookups together.

Full depth is an evidence standard, not a minimum number of calls. For an unlimited account, stress-test each important gap even if the opening results look good: try an independent mechanism or application vocabulary, inspect borderline titles and the tail, verify critical missing sources and use genuinely distinct partitions. For example, split a promising capped branch by process or application first if those discriminate better than years. Use non-overlapping year windows when a time span is missing; do not mechanically issue one query per year. For metered accounts, prioritize the same work by expected new eligible papers and whether it could change the conclusion. Ask about broadening scope only if necessary; never ask the user to calculate retrieval counts.

Before stopping, review all material branches against new *qualified* works after deduplication, not the number of raw hits. If a branch is resolved, mark it in the search map. If a promising split was deferred solely to the next review page, follow it in the same session before claiming completion. If a source remains unavailable, preserve it as a gap.

## Screening and Ranking Decisions

Apply eligibility before preference ranking. A directly relevant older circuit paper can outrank a new high-tier system paper that does not address the target circuit. Venue tier and year are useful priorities, not proof of relevance, validation or correctness. Keep a justified weak-venue match when it supplies unique target evidence; do not pad the list with prestigious but generic references.

Lite similarity is a retrieval signal, not a calibrated probability, and query families can have different score distributions. Do not adopt one universal cutoff or call every result above it a confirmed match. Inspect a diverse sample of promising and borderline titles, then hydrate plausible uncertain candidates. Literal `similarity=1` is not measured semantic certainty. Multiple paraphrases and metadata lookups must not inflate independent corroboration.

For each decisive inclusion or exclusion, identify the property actually supported by available metadata. Distinguish demonstrated operation from a proposed use, measured hardware from simulation, static operation from duty cycling, and a control signal from a switched signal path. Do not demand full-text metrics merely to discover papers, but do not invent them from abstracts. Missing evidence can justify an uncertainty note rather than automatic rejection.

For duplicate conflicts, preserve the raw records and inspect DOI, title, authors, year and publication status. Same title plus different DOIs can represent distinct publications; an online-first/print year difference is not by itself evidence of a different experiment. Label related versions only when supported, without imposing a large work-family analysis or merging them indiscriminately.

## Coverage and Failure Decisions

Assess coverage against the chosen research questions, not the number of papers or calls. A capped result page means the returned list may be truncated, not that every returned paper is relevant. Where useful, split a promising capped branch by mechanism, implementation or time window; do not split every full page automatically. A final top-10 request limits the reading list, not discovery to ten initial hits.

An exact-title or DOI query returning zero establishes only that this lookup did not retrieve the record under those selectors and filters. Check both identifiers, normalization and overly restrictive filters before reporting a suspected corpus omission. It does not prove the publication does not exist. Negative discovery results are even weaker evidence when vocabulary, indexing or source abstracts may be incomplete.

Separate three outcomes: planned requests completed; the scoped search reached practical diminishing returns; or work stopped because of a budget, outage or time limit. The collector can establish the first, not the second. Preserve unresolved branch IDs and meaningful deferred leads for a partial run. A sparse direction may legitimately produce only a few strong matches; generic adjacent work is not a substitute for missing target demonstrations.

Before accepting an apparent conclusion, check whether the most likely missed terminology or embedded-system form has been tested. When external checking is permitted, use primary sources to verify strong gap leads; do not turn a targeted gap check into an unbounded web survey. If the user prohibits web access, respect that limit rather than silently substituting private local data.

## Example: Pulsed Cryogenic LNA

This is an illustration of reasoning axes, not a mandatory keyword list for all topics:

|Angle|Why it matters|Possible Lite vocabulary|
|---|---|---|
|Direct application|Find explicit target demonstrations|pulsed cryogenic LNA for qubit readout|
|Duty-cycled operation|Some work describes energy use instead of pulses|duty-cycled low-temperature readout receiver amplifier|
|Bias mechanism|Gate/drain/supply switching may be titled differently|gate-pulsed HEMT amplifier; switched drain bias low-noise amplifier|
|Transient limits|Useful work may focus on recovery rather than application|noise settling, gain recovery, bias network ringing, fast start-up|
|Low-temperature device route|Compare meaningful implementation branches without imposing one|InP HEMT, SiGe HBT, cryo-CMOS switched-bias receiver|
|Measurement|A static noise plot does not establish pulsed recovery|time-resolved noise figure, transient noise characterization|
|System embedding|Power cycling can be part of a larger chip|duty-cycled qubit readout SoC, synchronized receiver activation|

A result mentioning a gate bias low-pass filter or shaped recovery waveform opens follow-ups on bias-network response, pre-emphasis or fast-recovery biasing. These terms must be investigated, not assumed to be demonstrated. A pulse-generator/control paper is not automatically a pulsed LNA. A room-temperature measurement method can be useful support but must not be labelled a cryogenic circuit experiment.

## Economical but Not Premature

- Spend Lite calls to explore distinct hypotheses and missing branches. Save tokens by returning titles first, batching identity lookups and storing full data in files.
- Do not save tokens by ignoring every paper whose title is uncertain; that undermines recall. Read the abstracts of genuinely plausible ambiguous candidates.
- Repeated top hits help corroborate relevance but do not rule out a different terminology cluster.
- If a query reaches the API result cap, consider dividing it by a meaningful mechanism, device route or time window. Do not blindly split every query.
- When evidence suggests a predecessor/follow-up, use author or title queries. Do not build a large work-family tree without a relevance reason.
- Finish with a selective web check, retaining only strong matches verified by primary sources. Record origin and precise evidence boundaries.
- Stop on resolved research branches and diminishing useful discoveries, not on an arbitrary number of calls. If service failures prevent this, retain a partial run and report it honestly.
- Treat API cost and agent context cost separately. Keep full responses on disk, read compact summaries, batch identity lookups and avoid repeatedly printing the same abstracts. A cheap Lite request can still be wasteful if it adds no useful evidence.
