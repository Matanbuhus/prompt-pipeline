# Prompt caching и стоимость токенов

Основано на разборе Habr «DeepSeek Flash 1214 взял 97% токенов из кеша. Почему на остальные 3% ушло 60% платы за ввод?»:
https://habr.com/ru/articles/1121296/

## Главный вывод

Высокий cache hit rate не означает низкую стоимость ввода. У DeepSeek цена
**miss-токена примерно в 50 раз выше hit-токена** (в примере статьи:
0,0051 $/1M за кеш и 0,255 $/1M за промах при выводе 1,02 $/1M).
Поэтому даже 2–3% промахов могут дать больше половины счёта за ввод.

Практический вывод для конвейеров:
- считайте **стоимость отдельно по hit/miss/выводу**, а не по среднему тарифу;
- держите **стабильный статический префикс** промпта (инструкции, схему, примеры) перед динамическим входом;
- не меняйте порядок/текст шаблона между чанками и этапами без необходимости;
- контролируйте `cache_hit_tokens` / `cache_miss_tokens` в `run.json`.

## Что уже поддерживает prompt-pipeline

`render_prompt()` ставит статический шаблон этапа перед `<untrusted_input>` —
это правильный порядок для префиксного кеша.

Запуск с ценами:

```powershell
python -m prompt_pipeline run `
  --input file.txt --out run --llm-cmd "python D:\llm-cli\deepseek_cli.py" `
  --preset kv `
  --price-in-per-1m 0.255 `
  --price-cache-hit-per-1m 0.0051 `
  --price-out-per-1m 1.02
```

CLI принимает `@@USAGE` с полями:
- `prompt_tokens`, `completion_tokens`, `total_tokens`;
- `prompt_cache_hit_tokens`, `prompt_cache_miss_tokens`;
- OpenAI-совместимый `prompt_tokens_details.cached_tokens`.

В `run.json` (и у чанков) появляются:
- `cache_hit_tokens`, `cache_miss_tokens`, `cache_hit_rate`;
- `cost_cache_hit_usd`, `cost_cache_miss_usd`, `cost_completion_usd`;
- `cost_usd`.

Если провайдер не отдаёт кеш-поля, старые расчёты (`price_in_per_1m` для всего
ввода) остаются совместимыми.

## Стабильность промпта (cache-prefix guard)

`render_prompt()` проверяет, что статический префикс этапа (`static_prompt_prefix`)
идёт **до** `<untrusted_input>`; если шаблон изменить так, что вход окажется
внутри статической части, будет `PipelineError`.

В каждом этапе `run.json` теперь фиксируются:
- `prompt_prefix_sha256` — хеш статического префикса;
- `prompt_prefix_chars` — его длина.

Если для одного и того же этапа хеш изменился между запусками/чанками — кеш
префикса будет промахиваться. Тесты также проверяют, что внутри одного
chunked-прогона хеши префиксов по этапам не меняются.

## Cost guard (бюджеты)

CLI `run` и `batch` поддерживают:

```powershell
python -m prompt_pipeline run --input file.txt --out run --llm-cmd "..." `
  --price-in-per-1m 0.255 --price-cache-hit-per-1m 0.0051 --price-out-per-1m 1.02 `
  --max-cost-usd 0.50 --max-miss-tokens 2000 --max-total-tokens 100000 `
  --budget-mode stop
```

- `--max-cost-usd` — лимит стоимости; `--max-miss-tokens` — лимит промахов;
  `--max-total-tokens` — лимит всех токенов.
- `--budget-mode stop` — остановиться после этапа/чанка/файла, который превысил
  лимит; уже выполненные этапы/чанки сохраняются (`status=budget_exceeded`,
  `stopped_early=true`, `budget` в `run.json`). Код выхода CLI — 2.
- `--budget-mode warn` — зафиксировать превышение, но продолжить
  (`status=budget_warning`).
- Если провайдер не отдаёт кеш-поля, `max_miss_tokens` считает все
  prompt-токены промахами.
- В `batch` при активном бюджете выполнение идёт последовательно; после
  превышения лимита новые файлы не запускаются, `batch_summary.json` содержит
  `status`, `budget`, `stopped_early`, `files`/`total_files`.

## Чек-лист перед большим батчем

1. Прогнать 1–2 запроса и проверить hit rate и долю стоимости miss-токенов.
2. Убедиться, что шаблон этапа не меняется между чанками.
3. Не вставлять дату, случайный ID, активные правила и другой динамический текст
   в начало статического промпта.
4. Для больших файлов сначала прогреть кеш коротким префиксом, затем идти чанками.
5. Сравнивать `cost_usd` до/после изменения шаблона, а не только hit rate.
