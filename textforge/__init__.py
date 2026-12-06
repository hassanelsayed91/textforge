"""TextForge - batch text transformations with a safe pipeline."""

from .core import (
    DEFAULT_BATCH_PATTERNS,
    ENCODINGS,
    OPERATIONS,
    OPERATION_NAMES,
    VERSION,
    BatchResult,
    Journal,
    Operation,
    Step,
    apply_pipeline,
    apply_step,
    collect_files,
    detect_encoding,
    human_size,
    list_journals,
    make_step,
    parse_pipeline,
    pipeline_to_spec,
    plan_batch,
    preview,
    read_file,
    run_batch,
    step_to_spec,
    text_stats,
    unified_diff,
    undo_journal,
    write_file,
)

__all__ = [
    "DEFAULT_BATCH_PATTERNS", "ENCODINGS", "OPERATIONS", "OPERATION_NAMES",
    "VERSION", "BatchResult", "Journal", "Operation", "Step",
    "apply_pipeline", "apply_step", "collect_files", "detect_encoding",
    "human_size", "list_journals", "make_step", "parse_pipeline",
    "pipeline_to_spec", "plan_batch", "preview", "read_file", "run_batch",
    "step_to_spec", "text_stats", "unified_diff", "undo_journal", "write_file",
]
__version__ = VERSION
