"""risk_router.py — Authenticated risk feedback & admin ML lifecycle APIs (Phase 6E).

Security invariants:
  - Feedback endpoints strictly enforce `Transaction.user_id == user.id` (zero IDOR).
  - Unverified user feedback is NEVER auto-used for retraining or model promotion.
  - Registry & drift monitoring endpoints require fresh DB-backed `require_admin`.
  - Policy endpoint explicitly reports `auto_block_enabled=false` & `decision_support_only=true`.
"""
from __future__ import annotations

import uuid
from datetime import datetime, timezone
from typing import Annotated, Any, Literal

from fastapi import APIRouter, Depends, HTTPException, Request, status
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import desc, select
from sqlalchemy.ext.asyncio import AsyncSession

from backend.auth import CurrentUser, get_current_user, require_admin
from backend.database import DriftReportRecord, RiskAlertFeedback, Transaction, get_session
from ml_models.registry import DEFAULT_REGISTRY_PATH, LocalModelRegistry

router = APIRouter(prefix="/api/risk", tags=["risk-ml"])

SessionDep = Annotated[AsyncSession, Depends(get_session)]
UserDep = Annotated[CurrentUser, Depends(get_current_user)]
AdminDep = Annotated[CurrentUser, Depends(require_admin)]

FeedbackStatus = Literal["recognized", "unrecognized", "false_alert", "needs_review", "unresolved"]


class FeedbackCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    transaction_id: uuid.UUID
    feedback_status: FeedbackStatus
    note: str | None = Field(default=None, max_length=300)


class FeedbackOut(BaseModel):
    id: str
    transaction_id: str
    model_version: str
    fraud_score: float
    risk_level: str
    feedback_status: str
    note: str | None
    updated_at: str


@router.get("/policy")
async def get_risk_policy(request: Request, _user: UserDep) -> dict[str, Any]:
    """Return active advisory risk-policy metadata (no sensitive internal training secrets)."""
    scorer = getattr(request.app.state, "scorer", None)
    if scorer is None:
        return {
            "available": False,
            "model_version": "unavailable",
            "decision_support_only": True,
            "auto_block_enabled": False,
            "note": "Fraud scorer is not initialized in this runtime.",
        }
    degraded = bool(getattr(scorer, "degraded", False))
    policy = getattr(scorer, "policy", None)
    return {
        "available": not degraded,
        "model_version": getattr(scorer, "model_version", "unknown"),
        "schema_version": getattr(scorer, "schema_version", "v1.0"),
        "policy_version": getattr(policy, "policy_version", "unknown"),
        "thresholds": {
            "medium": getattr(policy, "medium_threshold", 0.0),
            "high": getattr(policy, "high_threshold", 0.0),
            "critical": getattr(policy, "critical_threshold", 0.0),
        },
        "decision_support_only": True,
        "auto_block_enabled": False,
        "degraded": degraded,
        "disclaimer": (
            "Advisory risk scoring trained on synthetic data. "
            "High scores mean 'unusual / needs review', NOT confirmed fraud. "
            "Automated real-money blocking is disabled."
        ),
    }


@router.post("/feedback", response_model=FeedbackOut)
async def submit_risk_feedback(body: FeedbackCreate, session: SessionDep, user: UserDep) -> FeedbackOut:
    """Record tenant-scoped user review feedback without mutating transaction labels or retraining."""
    tx = (
        await session.execute(
            select(Transaction).where(Transaction.id == body.transaction_id, Transaction.user_id == user.id)
        )
    ).scalar_one_or_none()
    if tx is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Transaction not found")

    existing = (
        await session.execute(
            select(RiskAlertFeedback).where(
                RiskAlertFeedback.transaction_id == tx.id,
                RiskAlertFeedback.user_id == user.id,
            )
        )
    ).scalar_one_or_none()
    now = datetime.now(timezone.utc)
    if existing is None:
        fb = RiskAlertFeedback(
            user_id=user.id,
            transaction_id=tx.id,
            model_version=tx.model_version or "unknown",
            fraud_score=float(tx.fraud_score or 0.0),
            risk_level=tx.risk_level or "UNSCORED",
            feedback_status=body.feedback_status,
            note=body.note,
            updated_at=now,
        )
        session.add(fb)
        await session.commit()
        await session.refresh(fb)
    else:
        existing.feedback_status = body.feedback_status
        existing.note = body.note
        existing.updated_at = now
        await session.commit()
        await session.refresh(existing)
        fb = existing

    return FeedbackOut(
        id=str(fb.id),
        transaction_id=str(fb.transaction_id),
        model_version=fb.model_version,
        fraud_score=fb.fraud_score,
        risk_level=fb.risk_level,
        feedback_status=fb.feedback_status,
        note=fb.note,
        updated_at=fb.updated_at.isoformat(),
    )


@router.get("/feedback", response_model=list[FeedbackOut])
async def list_risk_feedback(session: SessionDep, user: UserDep) -> list[FeedbackOut]:
    rows = (
        await session.execute(
            select(RiskAlertFeedback)
            .where(RiskAlertFeedback.user_id == user.id)
            .order_by(desc(RiskAlertFeedback.updated_at))
            .limit(100)
        )
    ).scalars().all()
    return [
        FeedbackOut(
            id=str(fb.id),
            transaction_id=str(fb.transaction_id),
            model_version=fb.model_version,
            fraud_score=fb.fraud_score,
            risk_level=fb.risk_level,
            feedback_status=fb.feedback_status,
            note=fb.note,
            updated_at=fb.updated_at.isoformat(),
        )
        for fb in rows
    ]


@router.get("/admin/registry")
async def admin_list_model_registry(_admin: AdminDep) -> dict[str, Any]:
    """Admin-only view of the local manifest-based model registry."""
    reg = LocalModelRegistry(DEFAULT_REGISTRY_PATH)
    entries = [e.to_dict() for e in reg.list_entries()]
    return {"schema": "finmind-ml-registry-v1", "entries": entries, "count": len(entries)}


@router.get("/admin/drift")
async def admin_list_drift_reports(session: SessionDep, _admin: AdminDep) -> dict[str, Any]:
    """Admin-only list of recorded ML drift-monitoring reports."""
    rows = (
        await session.execute(
            select(DriftReportRecord).order_by(desc(DriftReportRecord.generated_at)).limit(25)
        )
    ).scalars().all()
    return {
        "reports": [
            {
                "id": str(r.id),
                "model_version": r.model_version,
                "status": r.status,
                "reference_n": r.reference_n,
                "current_n": r.current_n,
                "score_psi": r.score_psi,
                "generated_at": r.generated_at.isoformat(),
                "report": r.report_json,
            }
            for r in rows
        ],
        "count": len(rows),
    }
