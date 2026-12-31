"""registry.py — Lightweight local manifest-based ML artifact registry (Phase 6D).

Supports `candidate`, `validated`, `active`, and `archived` lifecycle states
with SHA-256 integrity checks, feature-schema compatibility validation,
explicit controlled promotion (NEVER auto-promoted), and safe rollback.
Never loads untrusted pickle/joblib files — only JSON manifests, ONNX, and LightGBM text boosters.
"""
from __future__ import annotations

import hashlib
import json
from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Final, Literal

from ml_models.features import validate_feature_schema

ModelStatus = Literal["candidate", "validated", "active", "archived"]

DEFAULT_REGISTRY_PATH: Final[Path] = Path(__file__).resolve().parent / "registry" / "manifest.json"
REQUIRED_ARTIFACTS: Final[tuple[str, ...]] = (
    "fraud_model.onnx",
    "lgbm_booster.txt",
    "calibrator.json",
    "feature_names.json",
    "model_metrics.json",
)


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        while chunk := f.read(1024 * 1024):
            h.update(chunk)
    return h.hexdigest()


@dataclass
class ModelRegistryEntry:
    model_id: str
    model_version: str
    feature_schema_version: str
    policy_version: str
    dataset_reference: str
    training_code_revision: str
    artifact_dir: str
    artifact_checksums: dict[str, str]
    status: ModelStatus = "candidate"
    metrics_summary: dict[str, Any] = field(default_factory=dict)
    dependency_versions: dict[str, str] = field(default_factory=dict)
    notes: str = ""
    created_at: str = field(default_factory=lambda: datetime.now(timezone.utc).isoformat())
    promoted_at: str | None = None

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def verify_artifact_dir(artifact_dir: Path, expected_checksums: dict[str, str] | None = None) -> dict[str, str]:
    """Verify all required artifacts exist, schema is valid, and checksums match if supplied."""
    actual: dict[str, str] = {}
    for name in REQUIRED_ARTIFACTS:
        p = artifact_dir / name
        if not p.is_file():
            raise ValueError(f"Missing required model artifact: {p}")
        digest = sha256_file(p)
        if expected_checksums and expected_checksums.get(name) and expected_checksums[name] != digest:
            raise ValueError(f"Checksum mismatch for artifact '{name}': expected {expected_checksums[name][:12]}..., got {digest[:12]}...")
        actual[name] = digest

    # Validate feature schema compatibility
    feat_names = json.loads((artifact_dir / "feature_names.json").read_text(encoding="utf-8"))
    validate_feature_schema(feat_names)

    # Validate calibrator JSON structure
    cal = json.loads((artifact_dir / "calibrator.json").read_text(encoding="utf-8"))
    if not isinstance(cal.get("x"), list) or not isinstance(cal.get("y"), list) or len(cal["x"]) < 2 or len(cal["x"]) != len(cal["y"]):
        raise ValueError("Invalid calibrator.json knot arrays")
    return actual


class LocalModelRegistry:
    """JSON manifest-backed registry enforcing integrity, validation, promotion & rollback."""

    def __init__(self, manifest_path: Path | str = DEFAULT_REGISTRY_PATH) -> None:
        self.manifest_path = Path(manifest_path)

    def _load(self) -> dict[str, Any]:
        if not self.manifest_path.is_file():
            return {"schema": "finmind-ml-registry-v1", "entries": []}
        return json.loads(self.manifest_path.read_text(encoding="utf-8"))

    def _save(self, data: dict[str, Any]) -> None:
        self.manifest_path.parent.mkdir(parents=True, exist_ok=True)
        self.manifest_path.write_text(json.dumps(data, indent=2), encoding="utf-8")

    def list_entries(self) -> list[ModelRegistryEntry]:
        data = self._load()
        return [ModelRegistryEntry(**e) for e in data.get("entries", [])]

    def get_active(self) -> ModelRegistryEntry | None:
        for e in self.list_entries():
            if e.status == "active":
                return e
        return None

    def register(self, entry: ModelRegistryEntry, *, verify_dir: Path | None = None) -> ModelRegistryEntry:
        if entry.status == "active":
            raise ValueError("Cannot register a model directly as 'active'; register as candidate/validated then promote().")
        if verify_dir is not None:
            entry.artifact_checksums = verify_artifact_dir(verify_dir, entry.artifact_checksums or None)
        data = self._load()
        entries = [e for e in data.get("entries", []) if e["model_version"] != entry.model_version]
        entries.append(entry.to_dict())
        data["entries"] = entries
        self._save(data)
        return entry

    def validate(self, model_version: str, *, base_dir: Path | None = None) -> ModelRegistryEntry:
        data = self._load()
        for e in data.get("entries", []):
            if e["model_version"] == model_version:
                art_dir = Path(e["artifact_dir"])
                if not art_dir.is_absolute() and base_dir is not None:
                    art_dir = base_dir / art_dir
                verify_artifact_dir(art_dir, e.get("artifact_checksums") or None)
                if e["status"] == "candidate":
                    e["status"] = "validated"
                self._save(data)
                return ModelRegistryEntry(**e)
        raise KeyError(f"Model version not found: {model_version}")

    def promote(self, model_version: str, *, base_dir: Path | None = None) -> ModelRegistryEntry:
        """Promote a `validated` or `archived` model to `active`, archiving the current active model."""
        data = self._load()
        target = next((e for e in data.get("entries", []) if e["model_version"] == model_version), None)
        if target is None:
            raise KeyError(f"Model version not found: {model_version}")
        if target["status"] not in ("validated", "archived"):
            raise ValueError(f"Only 'validated' or 'archived' models may be promoted (current: {target['status']})")
        art_dir = Path(target["artifact_dir"])
        if not art_dir.is_absolute() and base_dir is not None:
            art_dir = base_dir / art_dir
        verify_artifact_dir(art_dir, target.get("artifact_checksums") or None)
        for e in data["entries"]:
            if e["status"] == "active" and e["model_version"] != model_version:
                e["status"] = "archived"
        target["status"] = "active"
        target["promoted_at"] = datetime.now(timezone.utc).isoformat()
        self._save(data)
        return ModelRegistryEntry(**target)

    def rollback(self, target_version: str, *, base_dir: Path | None = None) -> ModelRegistryEntry:
        """Rollback active model to a previously archived compatible artifact."""
        return self.promote(target_version, base_dir=base_dir)
