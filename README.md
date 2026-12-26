# ChipSeeker UltraSearch

Let your own Codex or Claude Code drive [ChipSeeker](https://chipseeker.online): interpret a research direction, expand missing terminology, run adaptive literature searches, screen and deduplicate results, and save linked Markdown and offline HTML reports.

## Connect With One Prompt

**Have a private membership card?** Attach the original PNG to your own agent and ask it to connect using the card. Follow the [official card setup](https://chipseeker.online/ultrasearch) and the installed [card instructions](skills/chipseeker-ultra-search/references/remote-api.md) instead of the email steps. Do not share an unused image publicly. No email code is needed for a valid slot. This connects UltraSearch, not the website or admin console.

Send your agent:

> Install the ChipSeeker UltraSearch Skill from https://github.com/Yixuan-Miao/ChipSeeker-UltraSearch and connect only to https://chipseeker.online. Ask for my email if not connected, sign in with a verification code, and check my balance without displaying my key. Wait for my research request before searching.

Then, for example:

> I'm designing a 12-bit, 1 MS/s SAR ADC for sensor readout. How can I reduce nonlinearity from capacitor mismatch without digital calibration? Use ChipSeeker UltraSearch to shortlist papers from the past five years with measured silicon. Group them by technique and include measured INL, SNDR, power and links to the original papers.

For Gmail, check Spam and search for `in:anywhere subject:ChipSeeker`. Use only the latest unused six-digit code. You can also configure your API key privately. Do not share passwords, app passwords, codes or keys in public issues, screenshots or examples.

## Agent Installation Instructions

When the user requests installation or connection, perform the work with the available tools rather than handing manual download steps back to them:

1. Clone this repository, or obtain and extract its ZIP into a local tool directory. Do not clone the private service or download a paper database.
2. Find Python 3 and run `python install.py --client codex`, or `--client claude-code`. The installer uses only the Python standard library.
3. Read `SKILL.md` at the installed path and follow it in the current conversation. A new chat is not required to connect.
4. For a personal card use `activate --image PATH` as documented in the installed Skill. Otherwise configure the bundled `scripts/chipseeker_remote.py` using the user-supplied key, preferably through process-scoped `CHIPSEEKER_API_KEY`, and check `quota`. Do not echo credentials or store them in the repository or research output.
5. For email-only login, use `auth-send`, ask for the verification code, then use `auth-verify`. Retrieve the existing key; do not reset it.
6. Report connection status and balance briefly. If no topic was supplied, follow the installed Skill's [first-search example](skills/chipseeker-ultra-search/SKILL.md#first-search-example). Never run an example without authorization. For an actual topic, clarify only material scope ambiguities before spending search credits.
7. Ask whether the user wants broad coverage or precise matches if unclear. Follow up one decision at a time about the scope and technical boundaries, adapting to their answers. Do not ask them to choose a Token count. Use full depth for live unlimited access and evidence-guided batches for metered access. Honor explicit limits and reuse checkpoints on resume.

```text
git clone https://github.com/Yixuan-Miao/ChipSeeker-UltraSearch.git
cd ChipSeeker-UltraSearch
python install.py --client codex
```

Default locations are `~/.codex/skills/chipseeker-ultra-search` for Codex, respecting `CODEX_HOME`, and `~/.claude/skills/chipseeker-ultra-search` for Claude Code. Existing installations are backed up. Use `--skills-dir PATH` to choose another location.

For an older installation without `release.json`, pull the latest `main` and rerun the installer **once**. Credentials and checkpoints are separate; do not reactivate a card. Standard Codex and Claude Code installations then check at each research session's `quota` call or direct `search` / `collect` command. No search credit is charged for checking. Set `CHIPSEEKER_AUTO_UPDATE=0` to opt out.

Newer releases must match both the official website package and this repository's public SHA-256 manifest. Updates keep a sibling backup. Offline, customized, trial, custom-server and nonstandard installations continue unchanged. Maintainers: increment the integer in `release.json`, refresh the fingerprint using `installed_digest` in `scripts/skill_updates.py`, and publish the same tree to the service.

## Accounts and Tokens

Each email has one active API key. Resetting the key invalidates the old key without changing the email-owned balance. Card devices are separate; ask the issuer to revoke a lost card. Check live entitlement through the API rather than assuming it from a website membership name. If `quota.unlimited` is true, retrieval does not spend prepaid Tokens. Respect user budgets either way.

One UltraSearch Token pays for one successful Lite, Keyword or filtered-Lite API retrieval, including zero results. Abstract hydration is also a retrieval. Failed searches, authentication, quota checks, polling and local processing are free. An entire research session can use multiple Tokens; these are not language-model tokens. Account recharges and eligible one-time membership grants are administered by the service.

Your own AI performs query planning, expansion, screening and reporting. This public package contains a remote client and operating instructions, not the private service implementation, corpus or account secrets. The instructions are intentionally readable, not a security boundary.

## Search feedback

Codex or your other agent owns the search strategy. Give it the question and any hard constraints. The collector returns the complete union and a free offline feedback file. The agent uses branch exclusives, capped query tails and optional title aliases to decide what to inspect or search next. Exact DOI and title lookups stay separate from independent discoveries. See [query examples and replay](skills/chipseeker-ultra-search/references/query-spec.md). The search ends at a ranked set of matching papers and any open gaps. Downloads, library maintenance and extended design analysis are separate tasks.

## Research and Outputs

Choose coverage to find as much relevant work as possible, or precision for a shortlist of the closest papers. If the prompt is unclear, the agent asks first. Both start with the curated ChipSeeker library, then supplement meaningful gaps with verified external sources unless you request library-only search. Reports show the chosen objective and label where papers were found. Precision alone does not impose IEEE, recency or measurement constraints.

For a formal review after the initial screen, `research_output.py review-next --workspace WORKSPACE` produces a prioritized follow-up plan. Record selected checks with `--receipt FILE`, then screen newly found candidates before rendering. Index and external checks have independent limits and outcomes; a missing DOI in the index does not close a publisher or citation check.

For a credential-free offline acceptance run, execute `python skills/chipseeker-ultra-search/scripts/verify_circuit_review.py --parent OUTPUT_PARENT`. It generates paired reports from fixed public metadata and original-paper evidence. The installed Skill includes the same verification command and fixture.

For ambiguous prompts such as `ADC` or `CTLE`, the agent clarifies the intended direction. An explicit all-band or all-technology survey is a valid goal and is divided into branches. Quick trials remain bounded, representative searches.

For a scoped direction, the agent lays out distinct retrieval questions, learns new terms from titles and abstracts, and follows relevant leads. It does not equate paraphrase count, repeated top hits or an API candidate cap with completeness. Paper facts require source evidence; unknown or failed retrievals remain explicit.

The requested path is a parent folder. Each run creates `芯寻_<concise-topic>` containing `结果报告.md`, `结果报告.html` and `检索数据/`. Chinese filenames and report defaults are intentional; the operational instructions are English. The self-contained HTML embeds the ChipSeeker logo and supports offline search, filtering and sorting. Source/PDF links still depend on network connectivity and source access rights. Raw JSON, checkpoints and screening records stay in the data subfolder.
