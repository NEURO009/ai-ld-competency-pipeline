"""Reconciles unstructured Week-1 unsaid notes, PoC briefs, and KT transcripts against formal JDs."""

from __future__ import annotations

import re
from typing import Any, Dict, List


KNOWN_SKILL_KEYWORDS = {
    "argocd": ["argocd", "gitops", "canary"],
    "redis_cluster": ["redis", "lua", "hash-tag", "hash-tagged", "keys"],
    "opentelemetry": ["opentelemetry", "otel", "trace", "burn-rate", "grafana"],
    "slo_incident_handoff": ["pagerduty", "runbook", "handoff", "freeze checklist", "slo"],
    "feature_store_design": ["feature store", "offline/online"],
    "skew_leakage_governance": ["skew", "leakage", "point-in-time"],
    "architecture_adr": ["adr", "architecture review board"],
    "llm_eval_ops": ["faithfulness", "llm evaluation", "eval"],
    "python": ["python", "fastapi", "async"],
    "langgraph": ["langgraph", "agent loop", "stateful agent"],
    "hybrid_rag_pgvector": ["pgvector", "bm25", "hybrid retrieval", "rag"],
    "aws_eks_helm": ["eks", "helm", "irsa", "secrets manager"],
}


class AdhocDocumentReconciler:
    """Parses unstructured notes/transcripts/PoC briefs and reconciles them with formal JDs with provenance."""

    def reconcile(
        self,
        adhoc_doc: Dict[str, Any],
        formal_jd: Dict[str, Any],
        bronze_id: str,
    ) -> Dict[str, Any]:
        raw_text = str(adhoc_doc.get("raw_text", ""))
        lowered = raw_text.lower()

        detected_skills: List[str] = []
        for canonical_skill, keywords in KNOWN_SKILL_KEYWORDS.items():
            if any(kw in lowered for kw in keywords):
                detected_skills.append(canonical_skill)

        hints = adhoc_doc.get("extracted_hints", {})
        for s in hints.get("implied_skills", []):
            if s not in detected_skills:
                detected_skills.append(s)

        jd_skills = set(formal_jd.get("required_skills", []))
        confirmed_jd_skills = [s for s in detected_skills if s in jd_skills]
        delta_beyond_jd = [s for s in detected_skills if s not in jd_skills]

        # Extract actionable quirks & handoffs with line/clause provenance
        clauses = [c.strip() for c in re.split(r"(?<=[.;])\s+|\d+\)\s*", raw_text) if len(c.strip()) > 12]

        return {
            "reconciled_id": f"REC-{adhoc_doc['doc_id']}",
            "doc_id": adhoc_doc["doc_id"],
            "employee_id": adhoc_doc["employee_id"],
            "doc_type": adhoc_doc["doc_type"],
            "target_jd_id": formal_jd["jd_id"],
            "confirmed_jd_skills": confirmed_jd_skills,
            "unsaid_or_poc_delta_skills": delta_beyond_jd,
            "all_implied_skills": detected_skills,
            "legacy_quirks": hints.get("legacy_quirks", []),
            "undocumented_handoffs": hints.get("undocumented_handoffs", []),
            "urgency": hints.get("urgency", "medium"),
            "parsed_clauses": clauses,
            "provenance": {
                "bronze_id": bronze_id,
                "source_system": adhoc_doc["source_system"],
                "author_role": adhoc_doc["author_role"],
                "timestamp": adhoc_doc["timestamp"],
                "title": adhoc_doc["title"],
            },
        }
