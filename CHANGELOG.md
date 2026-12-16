# Changelog

## 0.1.0 — 2026-12-16

- Initial release: 4-stage generic prompt pipeline (`prepare`/`run`/`status`), stage prompts
  and intermediate markdown files, LLM-agnostic `--llm-cmd` runner.
- `kv` preset: extract errors/rules from free text, validate JSON records,
  `records.json` output and optional import into `agent-reliability` journal.
- CLI + Python API, mock LLM example, 5 unit tests, MIT license.
