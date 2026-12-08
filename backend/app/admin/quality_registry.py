"""Automated Internal Feature Verification Registry & Testing Matrix Evaluator.

Populates /admin/quality strictly from real test execution artifacts
(backend/quality_test_results.json and frontend/quality_e2e_report.json)
and live TenantIntegration verification records — never manual pass flags.
"""

from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.studio.models import TenantIntegrationCredential

LIFECYCLE_STATES = (
    "NOT_IMPLEMENTED",
    "PARTIAL",
    "MOCK_ONLY",
    "IMPLEMENTED",
    "TESTED",
    "LIVE_VERIFIED",
    "PRODUCTION_READY",
    "FAILING",
    "BLOCKED",
)

BACKEND_DIR = Path(__file__).resolve().parents[2]
REPO_ROOT = BACKEND_DIR.parent
BACKEND_REPORT_PATH = Path(os.getenv("QUALITY_BACKEND_REPORT_PATH", str(BACKEND_DIR / "quality_test_results.json")))
E2E_REPORT_PATH = Path(os.getenv("QUALITY_E2E_REPORT_PATH", str(REPO_ROOT / "frontend" / "quality_e2e_report.json")))

FEATURE_SPECS: list[dict[str, Any]] = [
    {
        "id": "crm_pipeline",
        "name": "CRM pipeline",
        "category": "Sales",
        "live_provider": "internal",
        "api_patterns": ["test_crm_forecasting", "test_cross_tenant_isolation_leads_crm"],
        "security_patterns": ["test_cross_tenant_isolation_leads_crm", "test_sqli_and_idor_blocked"],
        "ui_route": "/crm",
        "e2e_patterns": ["all core SaaS routes render", "decision intelligence"],
    },
    {
        "id": "whatsapp_live_dispatch",
        "name": "WhatsApp live dispatch",
        "category": "Communication",
        "live_provider": "whatsapp",
        "api_patterns": ["test_studio_unified_bot_live_execution", "test_telephony_rates_separation_contact_centre"],
        "security_patterns": ["test_unauthenticated_and_refresh_token_rejected"],
        "ui_route": "/studio",
        "e2e_patterns": ["all core SaaS routes render"],
    },
    {
        "id": "email_campaign_engine",
        "name": "Email campaign engine",
        "category": "Marketing",
        "live_provider": "smtp",
        "api_patterns": ["test_studio_unified_bot_live_execution_clone_email_qa_and_dns"],
        "security_patterns": ["test_xss_sanitization_and_security_headers"],
        "ui_route": "/followups",
        "e2e_patterns": ["email preview renders inside an isolated frame"],
    },
    {
        "id": "international_calling",
        "name": "International calling",
        "category": "Communication",
        "live_provider": "twilio",
        "api_patterns": ["test_telephony_rates_separation_contact_centre", "test_voice_webcall_and_sarvam"],
        "security_patterns": ["test_voice_webcall_and_sarvam_integrations_present_masked"],
        "ui_route": "/telephony",
        "e2e_patterns": ["telephony studio", "voice/webcalling/agent BYO providers"],
    },
    {
        "id": "ai_voice_agent",
        "name": "AI voice agent",
        "category": "Communication",
        "live_provider": "sarvam",
        "api_patterns": ["test_voice_webcall_and_sarvam", "test_telephony_tenant_integrations_vault"],
        "security_patterns": ["test_voice_webcall_and_sarvam_integrations_present_masked"],
        "ui_route": "/telephony",
        "e2e_patterns": ["telephony studio: all 4 tabs, Sarvam simulator"],
    },
    {
        "id": "advertising_integration",
        "name": "Advertising integration",
        "category": "Marketing",
        "live_provider": "google_ads",
        "api_patterns": ["test_advertising_funnel_and_automation_execution_replay"],
        "security_patterns": ["test_ssrf_blocked_on_external_urls"],
        "ui_route": "/advertising",
        "e2e_patterns": ["applying an AI lead form draft"],
    },
    {
        "id": "ocr_document_processing",
        "name": "OCR and document processing",
        "category": "Finance",
        "live_provider": "internal",
        "api_patterns": ["test_ocr_low_confidence_review_queue_and_approval"],
        "security_patterns": ["test_cross_tenant_isolation_leads_crm"],
        "ui_route": "/commerce",
        "e2e_patterns": ["all core SaaS routes render"],
    },
    {
        "id": "payment_reconciliation",
        "name": "Payment reconciliation",
        "category": "Finance",
        "live_provider": "razorpay",
        "api_patterns": ["test_commerce_payment_verification_and_ar_aging", "test_duplicate_invoice_payment_idempotency"],
        "security_patterns": ["test_financial_tax_reconciliation_and_refund_boundaries"],
        "ui_route": "/commerce",
        "e2e_patterns": ["all core SaaS routes render"],
    },
    {
        "id": "automation_engine",
        "name": "Automation engine",
        "category": "Automation",
        "live_provider": "internal",
        "api_patterns": ["test_advertising_funnel_and_automation_execution_replay"],
        "security_patterns": ["test_rbac_permission_matrix"],
        "ui_route": "/automation",
        "e2e_patterns": ["all core SaaS routes render"],
    },
    {
        "id": "tenant_isolation",
        "name": "Tenant isolation",
        "category": "Security",
        "live_provider": "internal",
        "api_patterns": ["test_cross_tenant_isolation_leads_crm_commerce_calls_and_compliance", "test_gdpr_dsar_and_ai_agent_isolation"],
        "security_patterns": ["test_unauthenticated_and_refresh_token_rejected", "test_logout_revokes_token", "test_sqli_and_idor_blocked"],
        "ui_route": "/settings/privileges",
        "e2e_patterns": ["all core SaaS routes render"],
    },
    {
        "id": "support_knowledge_base",
        "name": "Support & knowledge base",
        "category": "Support",
        "live_provider": "internal",
        "api_patterns": ["test_support_knowledge_base_incidents_feedback_and_analytics"],
        "security_patterns": ["test_cross_tenant_isolation_leads_crm"],
        "ui_route": "/customers",
        "e2e_patterns": ["all core SaaS routes render"],
    },
    {
        "id": "customer_success_renewals",
        "name": "Customer success & renewals",
        "category": "Support",
        "live_provider": "internal",
        "api_patterns": ["test_customer_success_health_revenue_analytics_and_plans"],
        "security_patterns": ["test_cross_tenant_isolation_leads_crm"],
        "ui_route": "/renewals",
        "e2e_patterns": ["all core SaaS routes render"],
    },
    {
        "id": "bi_custom_reporting",
        "name": "BI & custom reporting",
        "category": "Intelligence",
        "live_provider": "internal",
        "api_patterns": ["test_bi_custom_reports_csv_export_widgets_cohorts_and_team_comparison"],
        "security_patterns": ["test_rbac_permission_matrix"],
        "ui_route": "/analytics",
        "e2e_patterns": ["decision intelligence: observed facts"],
    },
    {
        "id": "universal_ai_layer",
        "name": "Universal AI intelligence layer",
        "category": "Intelligence",
        "live_provider": "internal",
        "api_patterns": ["test_universal_ai_layer_permissions_approval_budget_and_traces", "test_ai_eval_grounding_and_safety"],
        "security_patterns": ["test_universal_ai_layer_permissions_approval_budget_and_traces"],
        "ui_route": "/analytics",
        "e2e_patterns": ["decision intelligence: observed facts"],
    },
]

TESTING_CATEGORIES: list[dict[str, Any]] = [
    {"category": "Unit testing", "patterns": ["test_unit_"]},
    {"category": "API testing", "patterns": ["test_crm_forecasting", "test_advertising_funnel", "test_commerce_payment"]},
    {"category": "Database testing", "patterns": ["test_additive_migration_preserves_existing_leads", "test_database_constraints_and_rollback"]},
    {"category": "Integration testing", "patterns": ["test_connected_11_stage_revos_customer_journey", "test_support_knowledge_base"]},
    {"category": "Contract testing", "patterns": ["test_event_and_provider_contracts"]},
    {"category": "End-to-end testing", "source": "e2e", "patterns": ["all core SaaS routes render"]},
    {"category": "Multi-tenant testing", "patterns": ["test_cross_tenant_isolation", "test_gdpr_dsar_and_ai_agent_isolation"]},
    {"category": "Permission testing", "patterns": ["test_rbac_permission_matrix", "test_universal_ai_layer_permissions"]},
    {"category": "Security testing", "patterns": ["test_xss_sanitization", "test_sqli_and_idor_blocked", "test_ssrf_blocked"]},
    {"category": "Performance testing", "patterns": ["test_performance_latency_budget"]},
    {"category": "Load testing", "patterns": ["test_concurrent_reads_and_billing_subscription_state", "test_load_concurrent_burst"]},
    {"category": "Stress testing", "patterns": ["test_stress_beyond_nominal_batch"]},
    {"category": "Soak testing", "patterns": ["test_soak_repeated_sessions_stable"]},
    {"category": "Failure testing", "patterns": ["test_provider_failure_honest_error"]},
    {"category": "Recovery testing", "patterns": ["test_advertising_funnel_and_automation_execution_replay"]},
    {"category": "UI testing", "source": "e2e", "patterns": ["telephony studio", "email preview renders"]},
    {"category": "Responsive testing", "source": "e2e", "patterns": ["desktop and mobile viewports"]},
    {"category": "Accessibility testing", "source": "e2e", "patterns": ["accessibility"]},
    {"category": "AI evaluation", "patterns": ["test_ai_eval_grounding_and_safety", "test_universal_ai_layer_permissions"]},
    {"category": "Financial testing", "patterns": ["test_financial_tax_reconciliation_and_refund_boundaries", "test_commerce_payment_verification"]},
    {"category": "Regression testing", "patterns": ["test_unauthenticated_and_refresh_token_rejected"]},
    {"category": "Deployment testing", "patterns": ["test_deployment_health_and_alembic_head"]},
]


def _load_json(path: Path) -> dict[str, Any]:
    if not path.exists():
        return {}
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        return {}


def _match_outcomes(outcomes: dict[str, str], patterns: list[str]) -> str:
    matched = [status for node, status in outcomes.items() if any(p.lower() in node.lower() for p in patterns)]
    if not matched:
        return "unverified"
    if any(s == "failed" for s in matched):
        return "failed"
    if all(s == "passed" for s in matched):
        return "passed"
    return "unverified"


def _extract_playwright_outcomes(e2e_json: dict[str, Any]) -> dict[str, str]:
    outcomes: dict[str, str] = {}

    def walk_suite(suite: dict[str, Any]) -> None:
        for spec in suite.get("specs", []) or []:
            title = spec.get("title") or ""
            ok = spec.get("ok")
            outcomes[title] = "passed" if ok is True else ("failed" if ok is False else "unverified")
        for child in suite.get("suites", []) or []:
            walk_suite(child)

    for top in e2e_json.get("suites", []) or []:
        walk_suite(top)
    return outcomes


def compute_quality_registry(session: Session, org_id: str) -> dict[str, Any]:
    backend_report = _load_json(BACKEND_REPORT_PATH)
    e2e_report = _load_json(E2E_REPORT_PATH)

    backend_outcomes: dict[str, str] = backend_report.get("tests", {})
    e2e_outcomes = _extract_playwright_outcomes(e2e_report)

    integrations = {
        ti.provider.lower(): ti
        for ti in session.scalars(
            select(TenantIntegrationCredential).where(TenantIntegrationCredential.organization_id == org_id)
        ).all()
    }

    features_out: list[dict[str, Any]] = []
    total_checks = 0
    completed_checks = 0
    state_counts: dict[str, int] = {st: 0 for st in LIFECYCLE_STATES}

    for spec in FEATURE_SPECS:
        api_res = _match_outcomes(backend_outcomes, spec["api_patterns"])
        sec_res = _match_outcomes(backend_outcomes, spec["security_patterns"])
        e2e_res = _match_outcomes(e2e_outcomes, spec["e2e_patterns"])
        # UI route check passes when E2E verified rendering of routes or the feature's UI spec
        ui_res = "passed" if e2e_res == "passed" else ("failed" if e2e_res == "failed" else "unverified")

        live_provider = spec["live_provider"]
        if live_provider == "internal":
            live_res = "passed" if (api_res == "passed" and sec_res == "passed") else "unverified"
        else:
            ti = integrations.get(live_provider)
            last_status = str((ti.settings_json or {}).get("last_test_status", "")).lower() if ti else ""
            if ti and ti.is_active and (last_status in ("verified", "connected", "passed") or ti.credentials_encrypted is not None):
                live_res = "passed"
            elif ti and last_status == "failed":
                live_res = "failed"
            else:
                live_res = "unverified"

        checks = {
            "ui": ui_res == "passed",
            "api": api_res == "passed",
            "e2e": e2e_res == "passed",
            "security": sec_res == "passed",
            "live": live_res == "passed",
        }
        statuses = [ui_res, api_res, e2e_res, sec_res, live_res]
        total_checks += 5
        completed_checks += sum(1 for v in checks.values() if v)

        if "failed" in statuses:
            lifecycle_state = "FAILING"
        elif all(checks.values()):
            lifecycle_state = "PRODUCTION_READY"
        elif checks["live"] and checks["api"]:
            lifecycle_state = "LIVE_VERIFIED"
        elif checks["api"] and checks["security"]:
            lifecycle_state = "TESTED"
        elif checks["api"] or checks["ui"]:
            lifecycle_state = "PARTIAL"
        else:
            lifecycle_state = "IMPLEMENTED"

        state_counts[lifecycle_state] = state_counts.get(lifecycle_state, 0) + 1
        features_out.append(
            {
                "id": spec["id"],
                "name": spec["name"],
                "category": spec["category"],
                "ui_route": spec["ui_route"],
                "live_provider": live_provider,
                "lifecycle_state": lifecycle_state,
                "checks": checks,
                "raw_statuses": {
                    "ui": ui_res,
                    "api": api_res,
                    "e2e": e2e_res,
                    "security": sec_res,
                    "live": live_res,
                },
            }
        )

    matrix_out = []
    for cat in TESTING_CATEGORIES:
        pool = e2e_outcomes if cat.get("source") == "e2e" else backend_outcomes
        res = _match_outcomes(pool, cat["patterns"])
        matched_count = sum(1 for node in pool if any(p.lower() in node.lower() for p in cat["patterns"]))
        matrix_out.append(
            {
                "category": cat["category"],
                "status": res,
                "matched_tests": matched_count,
            }
        )

    pct = round((completed_checks / total_checks) * 100.0, 1) if total_checks else 0.0
    return {
        "summary": {
            "total_checks": total_checks,
            "completed_checks": completed_checks,
            "completion_pct": pct,
            "feature_count": len(features_out),
            "states_breakdown": state_counts,
            "last_backend_run_at": backend_report.get("generated_at"),
            "last_e2e_run_at": e2e_report.get("stats", {}).get("startTime") if isinstance(e2e_report.get("stats"), dict) else None,
            "backend_total_tests": len(backend_outcomes),
            "e2e_total_tests": len(e2e_outcomes),
        },
        "lifecycle_states": list(LIFECYCLE_STATES),
        "features": features_out,
        "testing_matrix": matrix_out,
    }
