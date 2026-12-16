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
from .kv import ground_records, import_records, parse_records, quote_in_source

__version__ = "0.2.0"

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
    "quote_in_source",
    "import_records",
    "__version__",
]
