"""Prompt pipeline: staged text analysis and Knowledge Vault extraction."""

from .pipeline import (
    PipelineError,
    STAGES,
    get_stages,
    prepare_run,
    render_prompt,
    run_pipeline,
    status,
)
from .kv import ground_records, ground_records_partial, import_records, parse_records, quote_in_source
from .duplicates import duplicate_report

__version__ = "0.2.1"

__all__ = [
    "PipelineError",
    "STAGES",
    "get_stages",
    "prepare_run",
    "render_prompt",
    "run_pipeline",
    "status",
    "parse_records",
    "ground_records",
    "ground_records_partial",
    "quote_in_source",
    "import_records",
    "duplicate_report",
    "__version__",
]
