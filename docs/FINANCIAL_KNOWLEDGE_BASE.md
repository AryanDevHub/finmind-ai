# FinMind AI — Authoritative Financial Knowledge Base (Phase 3)

> Last updated: **2026-12-31** · Design decisions: [ADR-0004](DECISIONS/0004-tax-engine-and-knowledge-architecture.md)

## 1. Dual-Domain Separation

| Domain | Storage | Scope | Access Control |
|---|---|---|---|
| **A. Private User Financial Evidence** | `document_chunks`, `extracted_financial_facts`, `tax_calculation_records` | Tenant-private | Authenticated `WHERE user_id = ...`; `REVOKE ALL` from `finmind_agent_ro` on private tax snapshots |
| **B. Public Reviewed Tax Knowledge** | `KNOWLEDGE_MANIFEST` (`knowledge.py`) + `tax_knowledge_documents` / `tax_knowledge_chunks` (Alembic `0006`) | Public, versioned | Read-only; never stores user PII or uploaded financial documents |

## 2. Metadata & Governance Schema

Every knowledge entry tracks:
- `doc_id` / `doc_key`, `title`, `issuing_authority`
- `source_url` (official primary portals: `incometax.gov.in`, `incometaxindia.gov.in`, `indiacode.nic.in`)
- `legislation`, `section_ref`, `tax_period` (`FY YYYY-YY` or `ALL`)
- `effective_from`, `effective_to`, `parser_version`, `content_checksum` (SHA-256)
- `verification_status`: `verified_summary` | `historical` | `requires_review` | `superseded`
- `superseded_by` (excludes superseded rules unless caller explicitly queries that historical tax year)

## 3. Current Coverage & Limitations

- **18 reviewed entries** covering FY 2025-26 New Regime slabs, FY 2024-25 historical slabs, Sec 87A rebate & marginal relief, Old Regime age-bracket slabs, Sec 16(ia) standard deduction, Sec 80C, Sec 80D, Sec 80CCD(1B), Sec 80CCD(2), Sec 10(13A)/Rule 2A HRA, Sec 80TTA/80TTB, surcharge & 4% cess, Sec 288A/288B rounding, Form 16 vs 26AS/AIS TDS reconciliation, unsupported scope boundaries, and a `requires_review` placeholder for Income-tax Act, 2025 (`FY 2026-27`).
- **Offline limitation:** Primary Gazette verbatim text for `Income-tax Act, 2025` and `Finance Act, 2026` could not be retrieved/verified offline; `kb-ita-2025-draft` is tagged `requires_review` and **excluded by default**.
- **Runtime vector retrieval limitation:** Schema includes `vector(384)` HNSW index (`ix_tax_kb_chunks_embedding_hnsw`), but live PostgreSQL `pgvector` retrieval is `BLOCKED` locally; the API transparently reports `retrieval_backend="curated_manifest_lexical_fallback"` and `pgvector_status="requires_postgres_runtime"`.
