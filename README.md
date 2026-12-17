# prompt-pipeline

**Четырёхэтапный конвейер промтов: ключевые слова → смысловые связи → структура → итоговый текст. Плюс пресет `kv` для извлечения ошибок/правил из текста в Knowledge Vault.**

Python 3.9+ · только стандартная библиотека · без зависимостей · MIT.

## Зачем

Один большой промт «проанализируй текст» размазывает внимание и не видно, где ошибка.
Здесь каждый этап — отдельный файл и отдельный промт; выход одного этапа становится входом
следующего, и на каждом шаге результат можно проверить и переиграть.

Сделано по `GUIDE.md` из папки `D:\Мусор\projects\prompt_pipeline`.

## Установка

```bash
cd prompt-pipeline
pip install -e .
# или без установки:
set PYTHONPATH=src        # PowerShell: $env:PYTHONPATH="src"
python -m prompt_pipeline --help
```

## Быстрый старт

```bash
# 1. Посмотреть промты и подготовить каталог запуска (без вызова модели)
python -m prompt_pipeline prepare --input examples/sample.txt --out runs/demo --preset generic

# 2. Прогнать все 4 этапа через любой LLM CLI (читает промт из stdin, пишет ответ в stdout)
python -m prompt_pipeline run --input examples/sample.txt --out runs/demo \
  --llm-cmd "your-llm-cli" --preset generic

# 3. Проверить, какие этапы уже есть
python -m prompt_pipeline status --out runs/demo
```

В `runs/demo/` появятся:
```
input.md
prompts/01_keywords.prompt.md ... 04_output.prompt.md
01_keywords.md
02_relations.md
03_structure.md
04_output.md
run.json
```

`--llm-cmd` — любая оболочка-однострочник: CLI DeepSeek/OpenAI, локальная модель или простой
скрипт-обёртка. Конвейер сам передаёт промт в stdin и забирает stdout.

Демо без модели (детерминированный mock):

```bash
python -m prompt_pipeline run --input examples/sample.txt --out runs/mock \
  --llm-cmd "python examples/mock_llm.py" --preset generic
```

## Пресет `kv` — извлечение правил для Knowledge Vault

Четыре этапа: ошибки и уроки → связи `симптом → причина → правило` → JSON-записи → финальная
проверка JSON. На выходе — `records.json`, который можно импортировать в журнал
[agent-reliability](https://github.com/Matanbuhus/agent-reliability):

```bash
# после установки agent-reliability (или PYTHONPATH на его src)
python -m prompt_pipeline run --input errors.txt --out runs/kv \
  --llm-cmd "your-llm-cli" --preset kv --journal-root . --active
# или отдельно:
python -m prompt_pipeline import-kv --records runs/kv/records.json --root .
```

Финальный JSON обязан содержать дословную `quote`; конвейер проверяет вхождение
цитаты в исходный текст и только потом пишет `records.json`. Импортированные записи
кладутся в архив как кандидаты (`proposed`); для активации нужно подтверждение
`python -m agent_reliability journal confirm --root . --ids E-001 --confirm`.

По умолчанию `kv` работает в режиме **карантина**: записи с недоказанной цитатой
попадают в `quarantine.json` (`quote_verified: false`), а не роняют весь чат.
Флаг `--strict` возвращает старое поведение (падение при любой плохой цитате).
Отчёт по дублям, качеству, дедуп и батч:

```bash
python -m prompt_pipeline duplicates --dir runs --threshold 0.85
python -m prompt_pipeline quality --dir runs --out quality.json
python -m prompt_pipeline pine-api-check --dir runs --out pine_api.json --strict
python -m prompt_pipeline claims-check --input article.md --strict
python -m prompt_pipeline dedupe --dir runs --out deduped.json --threshold 0.8
python -m prompt_pipeline batch --inputs-dir texts --out batch --llm-cmd "your-llm" \
  --chunk-chars 100000 --workers 6 --resume --price-in-per-1m 0.27 --price-out-per-1m 1.10
```

`quality` — детерминированная проверка опоры на цитату и полезности; `external_verified`
всегда false. `--resume` переиспользует готовые этапы/чанки. `usage` считает токены
(из маркера провайдера `@@USAGE` или оценкой) и стоимость при заданных ценах.
Для `run` доступны `--strict`, `--chunk-chars`, `--resume`, `--dedupe`.
Дубликаты по `where + symptom + cause + rule + quote` пропускаются.

## Python API

```python
from prompt_pipeline import prepare_run, run_pipeline, status, parse_records, import_records

meta = run_pipeline(text, "runs/x", llm_cmd="my-llm", preset="kv")
records = parse_records(open("runs/x/04_output.md").read())
import_records(records, journal_root=".")
```

## Этапы (generic)

1. **Ключевые слова и смысловое ядро** — 5–7 слов ядра, второй уровень, что не вошло, пробелы.
2. **Семантические связи** — граф связей, центральный узел, изолированные понятия.
3. **Структура** — заголовки/тезисы, что перенести/убрать/добавить.
4. **Финальный текст** — сборка по структуре с сохранением ядра (исходный текст + структура).

## Ограничения

- Качество зависит от команды-модели в `--llm-cmd`; конвейер не вызывает модель сам.
- Нет параллельного прогона этапов (они последовательны по определению).
- В `kv`-пресете финальный этап обязан вернуть валидный JSON-массив; иначе запуск падает с ошибкой.
- Длинный текст может не влезть в контекст модели — разбивайте на части.

## Тесты

```bash
set PYTHONPATH=src
python -m unittest discover -s tests -v
```
