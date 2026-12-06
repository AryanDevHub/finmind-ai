"""Programmatic job runner entry point."""
from __future__ import annotations

from data_engineering.config.settings import get_de_config
from data_engineering.orchestration.pipeline import FinMindETLPipeline, PipelineExecutionResult


def run_job(
    *,
    env: str = "local",
    source: str = "synthetic",
    num_records: int = 100_000,
    seed: int = 42,
    csv_path: str | None = None,
) -> PipelineExecutionResult:
    cfg = get_de_config(env)
    pipeline = FinMindETLPipeline(config=cfg)
    return pipeline.run(
        source=source,  # type: ignore[arg-type]
        num_records=num_records,
        seed=seed,
        csv_path=csv_path,
    )
