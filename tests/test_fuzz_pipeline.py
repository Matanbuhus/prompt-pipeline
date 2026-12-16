import random
import string
import sys
import unittest
from pathlib import Path

SRC = Path(__file__).resolve().parents[1] / "src"
sys.path.insert(0, str(SRC))

from prompt_pipeline import PipelineError, parse_records


class PipelineFuzzTests(unittest.TestCase):
    def test_parse_records_only_raises_pipeline_error(self):
        rng = random.Random(2026)
        alphabet = string.printable + "абвгдеёжзийклмнопрстуфхцчшщъыьэюя"
        for _ in range(500):
            text = "".join(rng.choice(alphabet) for _ in range(rng.randint(0, 120)))
            try:
                parse_records(text)
            except PipelineError:
                pass


if __name__ == "__main__":
    unittest.main()
