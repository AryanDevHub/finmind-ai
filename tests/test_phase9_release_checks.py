"""test_phase9_release_checks.py — Phase 9 release-gate, worker-isolation & contract verification."""
from __future__ import annotations

import subprocess
import sys
from pathlib import Path

from backend.settings import Settings
from ml_models.registry import LocalModelRegistry, verify_artifact_dir
from ml_models.scorer import FraudScorer

ROOT = Path(__file__).resolve().parent.parent


def test_default_safety_gates_are_all_closed() -> None:
    s = Settings(_env_file=None, secret_key="x" * 40)
    assert s.agent_v2_private_data_enabled is False
    assert s.docs_real_uploads_enabled is False
    assert s.document_external_llm_enabled is False
    assert s.de_execution_enabled is False


def test_de_worker_imports_without_backend_or_ml_deps() -> None:
    """Proves `data_engineering.worker` never pulls in FastAPI, backend.tasks, ml_models, torch, or lightgbm."""
    code = (
        "import sys; "
        "import data_engineering.worker as w; "
        "assert 'finmind.run_de_pipeline' in w.de_celery_app.tasks; "
        "assert w.de_celery_app.conf.task_default_queue == 'data_engineering'; "
        "forbidden = ('fastapi', 'backend.tasks', 'ml_models', 'torch', 'sentence_transformers', 'lightgbm', 'onnxruntime'); "
        "loaded = [m for m in forbidden if m in sys.modules]; "
        "assert not loaded, f'Unexpected imports in de_worker: {loaded}'; "
        "res = w.run_de_pipeline({'pipeline_run_id': 'r1', 'batch_id': 'b1'}); "
        "assert res['status'] == 'FAILED' and 'DE_EXECUTION_ENABLED is false' in res['reason']; "
        "print('OK')"
    )
    proc = subprocess.run([sys.executable, "-c", code], cwd=ROOT, capture_output=True, text=True, check=False)
    assert proc.returncode == 0, f"stderr={proc.stderr} stdout={proc.stdout}"
    assert "OK" in proc.stdout


def test_dockerfile_de_does_not_depend_on_backend_copy() -> None:
    text = (ROOT / "Dockerfile.data-engineering").read_text(encoding="utf-8")
    assert "requirements-worker.txt" in text
    assert "COPY backend/" not in text
    compose = (ROOT / "docker-compose.yml").read_text(encoding="utf-8")
    assert "data_engineering.worker" in compose
    assert "-Q" in compose and "data_engineering" in compose


def test_active_fraud_model_registry_checksums_and_strict_load() -> None:
    art = ROOT / "ml_models"
    reg = LocalModelRegistry(art / "registry" / "manifest.json")
    active = reg.get_active()
    assert active is not None
    assert active.model_version == "a5c138cbc1af"
    checksums = verify_artifact_dir(art, active.artifact_checksums)
    assert len(checksums) == 5
    scorer = FraudScorer(art, strict=True)
    assert not scorer.degraded
    assert scorer.model_version == active.model_version
    assert scorer.policy.auto_block_enabled is False
