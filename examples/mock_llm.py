"""Deterministic mock LLM for trying prompt-pipeline without a real model.

Reads the prompt from stdin, detects the stage from the prompt header and
prints a placeholder answer.  For ``--preset kv`` the final stage returns a
valid JSON array with one example record.
"""
import json
import sys

try:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
except Exception:
    pass

p = sys.stdin.read()
if "Этап 4" in p:
    if "валидный JSON" in p or "Валидатор" in p:
        print(json.dumps([
            {
                "category": "code",
                "symptom": "AttributeError in parser after rename",
                "cause": "renamed field without updating references",
                "rule": "grep all references after renaming a field",
                "quote": "после переименования поля",
                "where": "parser.py",
            }
        ], ensure_ascii=False))
    else:
        print("ФИНАЛЬНЫЙ ТЕКСТ (mock)")
elif "Этап 3" in p:
    print("## Предлагаемая структура\n1. parser")
elif "Этап 2" in p:
    print("## Граф связей\n- parser -> AttributeError: причина")
elif "Этап 1" in p:
    print("## Ядро\n- parser — 10 — центральное понятие")
else:
    print("MOCK")
