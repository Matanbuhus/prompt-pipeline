"""Prompt pipeline: staged text analysis and Knowledge Vault extraction."""

from .pipeline import (
    PipelineError,
    STAGES,
    get_stages,
    prepare_run,
    render_prompt,
    run_chunked,
    run_pipeline,
    split_text_chunks,
    status,
)
from .kv import ground_records, ground_records_partial, import_records, parse_records, quote_in_source
from .duplicates import dedupe_records, duplicate_report
from .quality import assess_record, assess_records
from .pine_api_check import check_records as pine_check_records, check_text as pine_check_text, load_reference as load_pine_reference

__version__ = "0.3.1"

__all__ = [
    "PipelineError",
    "STAGES",
    "get_stages",
    "prepare_run",
    "render_prompt",
    "run_pipeline",
    "run_chunked",
    "split_text_chunks",
    "status",
    "parse_records",
    "ground_records",
    "ground_records_partial",
    "quote_in_source",
    "import_records",
    "duplicate_report",
    "dedupe_records",
    "assess_record",
    "assess_records",
    "pine_check_text",
    "pine_check_records",
    "load_pine_reference",
    "__version__",
]
