# Financial claims / disclosure policy (working aid)

Status: **review aid, not legal advice.** It is based on the planned Russian register of
financial bloggers and ethics code reported in December 2026 (Bank of Russia / Izvestia;
target Q1 2027): no guaranteed-return promises, no audience manipulation, no hidden
investment advice, no promotion of illegal financial services, disclose conflicts.

**Mandatory rule for our publications:** every article related to finance, trading or the
economy (including CGT, markets, macro, crypto, oil/gold, rates, inflation) must include a
short disclaimer + conflict-of-interest disclosure. `claims-check --strict` enforces this
as a pre-publication gate; "economy" topics are detected by the `_FIN` list in
`claims_check.py`.

Source: https://incrussia.ru/news/finansovym-blogeram-zapretyat-obeshhat-garantirovannuyu-dohodnost/

## Run

```bash
python -m prompt_pipeline claims-check --input article.md --strict
```

The check returns:
- `violations` — `guaranteed_return`, `manipulation`, `hidden_advice`, `illegal_service`;
- `missing_disclosures` — when financial terms are present: `not_investment_advice`, `risk`, `conflict`;
- `is_financial`, `ok`, per-file `results`.

`--strict` exits 1 if `ok` is false. It is deliberately conservative and may flag
analysis that discusses trading signals; review each hit in context.

## Suggested disclaimer

> Материал не является индивидуальной инвестиционной рекомендацией. Инвестиции связаны с риском, возможна потеря вложенных средств. Автор может иметь позицию в упомянутых активах; это раскрытие конфликта интересов. Приведённые примеры — для разработки и анализа, а не призыв к сделкам.

## Boundaries

- Patterns are heuristic; no LLM and no legal interpretation.
- It does not verify factual accuracy of numbers/returns.
- Regulation status can change; confirm with legal counsel before publishing.
- English patterns cover common `guaranteed return` / `risk-free` phrases only.
