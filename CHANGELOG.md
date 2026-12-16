# Changelog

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
