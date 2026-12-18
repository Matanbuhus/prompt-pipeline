# Changelog

## 0.4.4 — 2026-12-18

- Cache-prefix guard: `render_prompt()` enforces that the static stage prefix
  precedes `<untrusted_input>`.
- `run.json` stages now record `prompt_prefix_sha256` and `prompt_prefix_chars`.
- Tests: prefix-before-input for all stages, per-stage prefix hash, and prefix
  stability across chunks; 23 tests.

## 0.4.3 — 2026-12-18

- Cost guard: `--max-cost-usd`, `--max-miss-tokens`, `--max-total-tokens`,
  `--budget-mode stop|warn` for `run`/`batch`.
- `run.json` gets `status` (`ok` / `budget_warning` / `budget_exceeded`),
  `budget` and `stopped_early`; already completed stages/chunks are kept.
- Batch stops scheduling new inputs on a hard budget, records
  `files`/`total_files`/`stopped_early` in `batch_summary.json`; CLI exit code 2.
- Miss-token budget falls back to prompt tokens when provider cache data is absent.
- Tests: 20 tests.

## 0.4.2 — 2026-12-18

- Cache-aware cost accounting: normalize `prompt_cache_hit_tokens` /
  `prompt_cache_miss_tokens` / `prompt_tokens_details.cached_tokens`;
  separate hit/miss/completion costs and cache hit rate in `run.json`.
- New CLI flag `--price-cache-hit-per-1m` (falls back to `--price-in-per-1m`).
- `deepseek_cli.py` forwards provider cache fields in `@@USAGE`.
- Docs: `docs/CACHE_AND_COST.md` (high hit rate ≠ low cost; keep static prefix stable).
- Tests: 16 tests (cache-aware cost).

## 0.4.1 — 2026-12-17

- `claims-check` now treats economy/markets/macro/rates/inflation/oil/gold/crypto terms
  as financial content and requires disclaimers + conflict disclosure.
- Policy docs: all finance/trading/economy articles must carry disclaimer + conflict disclosure.
- 15 tests.

## 0.4.0 — 2026-12-17

- `claims-check`: financial-claims / disclosure triage (`guaranteed_return`,
  `manipulation`, `hidden_advice`, `illegal_service`; required `not_investment_advice`,
  `risk`, `conflict` disclosures when financial terms are present); CLI with `--strict`.
- `docs/FINANCE_CLAIMS_POLICY.md` checklist and disclaimer; not legal advice.
- `agent-reliability` core 0.8.0 adds portable **Agent Skill**
  (`skills/agent-reliability/SKILL.md` + references).
- 15 tests.

## 0.3.1 — 2026-12-17

- `pine-api-check` / `pine_api_check`: check `ta.*` and `math.*` identifiers against
  a bundled Pine Script v6 reference snapshot (ta 67, math 28); ignores comments and
  string literals; catches non-existent replacements such as `ta.percentilerank`
  while accepting `ta.percentile_nearest_rank`.
- Integrated into `quality`: unknown Pine API identifiers add the `unknown_pine_api`
  flag and lower truth/usefulness (record still needs human/external review).
- Optional custom reference JSON via `--reference`; `--strict` exits 1 on unknowns.
- 14 tests.

## 0.3.0 — 2026-12-17

- Truth-support/usefulness triage (`assess_record(s)`, `quality.json`, `quality` CLI);
  explicitly never claims external verification.
- Built-in chunking for kv (`split_text_chunks`, `run_chunked`, `--chunk-chars`).
- Resume (`--resume`) with prompt/input hashes; usage/cost accounting per stage and
  run (`--price-in-per-1m`, `--price-out-per-1m`; provider `@@USAGE` marker or estimate).
- Batch CLI (`batch`) with workers, resume, chunking, cost summary.
- Semantic dedupe (`dedupe_records`, `dedupe` CLI, `import-kv --dedupe`); bulk import via
  core `add_many`.
- 13 tests.

## 0.2.1 — 2026-12-17

- KV runs default to **quarantine** mode: records with ungrounded quotes go to
  `quarantine.json` (`quote_verified: false`, `quarantine_reason`) instead of
  failing the whole chat; `--strict` keeps the old fail-fast behavior.
- New `duplicates` CLI + `duplicate_report()` (exact and token-Jaccard near
  duplicates) for scaling review.
- Tests: 9 (quarantine keeps valid records, duplicate report).

## 0.2.0 — 2026-12-16

- `kv` preset requires a verbatim `quote` in the final JSON and validates it
  against the source text (`ground_records`); `records.json` carries `source`
  and `quote_verified`.
- Imports always land as `proposed` candidates; promotion needs
  `journal confirm --confirm`.
- Strict field format in `kv` stage prompts.

## 0.1.0 — 2026-12-16

- Initial release: 4-stage generic prompt pipeline (`prepare`/`run`/`status`), stage prompts
  and intermediate markdown files, LLM-agnostic `--llm-cmd` runner.
- `kv` preset: extract errors/rules from free text, validate JSON records,
  `records.json` output and optional import into `agent-reliability` journal.
- CLI + Python API, mock LLM example, 5 unit tests, MIT license.
