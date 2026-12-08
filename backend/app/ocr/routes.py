"""API endpoints for Smart Document OCR, Multi-Attachment Ingestion, and Autonomous SME Financial Updates."""

import logging
from typing import Any, Dict, List, Optional

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile, status
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.auth.dependencies import TenantContext, get_tenant_context, require_role
from app.database import get_db
from app.ocr import service
from app.security_utils import sanitize_filename
from app.studio.models import LeadDocumentOCR

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/ocr", tags=["Smart Document OCR & Ledgers"])


@router.post("/scan-invoice")
async def scan_invoice(
    lead_id: str = Form(...),
    document_type: str = Form("invoice"),
    file: UploadFile = File(...),
    ctx: TenantContext = Depends(require_role("rep")),
    session: Session = Depends(get_db),
):
    """
    Uploads a PDF, image, ledger, or invoice document, runs Tesseract OCR & regex heuristics,
    extracts GSTIN, invoice number, and outstanding amount, and triggers the autonomous agent
    to update the Lead record.
    """
    safe_name = sanitize_filename(file.filename or "invoice.pdf")
    content = await file.read(15 * 1024 * 1024 + 1)
    if len(content) > 15 * 1024 * 1024:
        raise HTTPException(status_code=413, detail="Document exceeds 15MB limit.")

    try:
        record = service.process_lead_document(
            session=session,
            org_id=ctx.org_id,
            lead_id=lead_id,
            filename=safe_name,
            content_bytes=content,
            document_type=document_type,
        )
        session.commit()
        return {
            "status": "success",
            "document_id": record.id,
            "filename": record.filename,
            "lead_id": record.lead_id,
            "extracted_data": record.extracted_data,
            "confidence_score": record.ocr_confidence,
            "review_status": record.status,
            "message": "Document saved for review. Confirm the extracted values before they enter the ledger.",
        }
    except ValueError as exc:
        session.rollback()
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except Exception as exc:
        session.rollback()
        logger.error("OCR extraction failed: %s", exc)
        raise HTTPException(status_code=500, detail="Could not process the document.") from exc


@router.post("/scan-batch")
async def scan_batch_documents(
    lead_id: str = Form(...),
    document_type: str = Form("invoice"),
    files: List[UploadFile] = File(...),
    ctx: TenantContext = Depends(require_role("rep")),
    session: Session = Depends(get_db),
):
    """
    Batch uploads multiple SME documents (invoices, bills, ledgers).
    Runs Tesseract OCR across all attachments, saves records, and triggers the autonomous
    agent to compute cumulative invoiced amount, total outstanding balance, and updates the Lead.
    """
    if not files:
        raise HTTPException(status_code=400, detail="No files uploaded.")

    processed_records = []
    errors = []

    for file in files:
        safe_name = sanitize_filename(file.filename or "document.pdf")
        content = await file.read(15 * 1024 * 1024 + 1)
        if len(content) > 15 * 1024 * 1024:
            errors.append(f"{safe_name}: exceeds 15MB limit")
            continue
        try:
            with session.begin_nested():
                record = service.process_lead_document(
                    session=session,
                    org_id=ctx.org_id,
                    lead_id=lead_id,
                    filename=safe_name,
                    content_bytes=content,
                    document_type=document_type,
                )
            processed_records.append({
                "id": record.id,
                "filename": record.filename,
                "extracted_data": record.extracted_data,
                "confidence_score": record.ocr_confidence,
                "review_status": record.status,
            })
        except Exception as exc:
            logger.warning("Batch processing failed for %s: %s", safe_name, exc)
            errors.append(f"{safe_name}: could not save the document")

    session.commit()
    return {
        "status": "success",
        "processed_count": len(processed_records),
        "documents": processed_records,
        "errors": errors,
        "message": f"Saved {len(processed_records)} document(s) for review.",
    }


@router.post("/lead/{lead_id}/resync")
def resync_lead_financials(
    lead_id: str,
    ctx: TenantContext = Depends(require_role("rep")),
    session: Session = Depends(get_db),
):
    """
    Autonomous Financial Agent Resync:
    Recalculates cumulative outstanding amounts, total invoiced revenue, overdue counts,
    and financial health status across all attached documents for the lead, updating the lead entity.
    """
    try:
        summary = service.aggregate_and_update_lead_financials(session, ctx.org_id, lead_id)
        session.commit()
        return {
            "status": "success",
            "message": "Lead financial fields synchronized across all attachments.",
            "financial_summary": summary,
        }
    except ValueError as exc:
        session.rollback()
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except Exception as exc:
        session.rollback()
        raise HTTPException(status_code=500, detail=str(exc)) from exc


@router.get("/lead/{lead_id}/financial-summary")
def get_lead_financial_summary(
    lead_id: str,
    ctx: TenantContext = Depends(get_tenant_context),
    session: Session = Depends(get_db),
):
    """Retrieves live aggregate financial telemetry for the SME lead."""
    from app.models import Lead
    lead = session.get(Lead, lead_id)
    if not lead or lead.organization_id != ctx.org_id:
        raise HTTPException(status_code=404, detail="Lead not found.")

    docs = service.list_lead_ocr_documents(session, ctx.org_id, lead_id)
    lead_extra = lead.extra or {}
    cf = lead.custom_fields or {}

    return {
        "lead_id": lead.id,
        "company_name": lead.company_name,
        "revenue": lead.revenue,
        "outstanding_amount": lead_extra.get("outstanding_amount", "₹ 0.00"),
        "total_invoiced": lead_extra.get("total_invoiced", "₹ 0.00"),
        "overdue_amount": lead_extra.get("overdue_amount", "₹ 0.00"),
        "overdue_count": lead_extra.get("overdue_count", 0),
        "gstin": lead_extra.get("gstin"),
        "pan": lead_extra.get("pan"),
        "financial_health": lead_extra.get("sme_financial_health", "awaiting_review"),
        "invoices_count": sum(d.document_type == "invoice" and not service.requires_review(d) for d in docs),
        "pending_review_count": sum(service.requires_review(d) for d in docs),
        "detailed_financials": cf.get("sme_financials", {}),
        "last_financial_audit": lead_extra.get("last_financial_audit"),
    }


@router.get("/lead/{lead_id}/documents")
def get_lead_documents(
    lead_id: str,
    ctx: TenantContext = Depends(get_tenant_context),
    session: Session = Depends(get_db),
):
    """Retrieves all OCR-processed invoices and financial attachments for a lead."""
    docs = service.list_lead_ocr_documents(session, ctx.org_id, lead_id)
    return [
        {
            "id": d.id,
            "lead_id": d.lead_id,
            "filename": d.filename,
            "document_type": d.document_type,
            "extracted_data": {} if service.is_legacy_sample(d) and service.requires_review(d) else d.extracted_data,
            "confidence_score": d.ocr_confidence,
            "status": "needs_review" if service.requires_review(d) else d.status,
            "created_at": d.created_at,
            "raw_text": "" if service.is_legacy_sample(d) else d.raw_text,
        }
        for d in docs
    ]


@router.get("/lead/{lead_id}/export-pdf")
def export_lead_ledger_pdf(
    lead_id: str,
    ctx: TenantContext = Depends(get_tenant_context),
    session: Session = Depends(get_db),
):
    """Generates and downloads an executive-ready SME Statement of Account & Ledger Audit PDF."""
    from fastapi.responses import Response
    from app.models import Lead

    try:
        pdf_bytes = service.generate_sme_ledger_pdf(session, ctx.org_id, lead_id)
        lead = session.get(Lead, lead_id)
        safe_name = sanitize_filename(lead.company_name if lead else "SME").replace(" ", "_")
        filename = f"{safe_name}_Statement_of_Account.pdf"
        return Response(
            content=pdf_bytes,
            media_type="application/pdf",
            headers={"Content-Disposition": f'attachment; filename="{filename}"'},
        )
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except Exception as exc:
        logger.error("Failed to generate PDF ledger: %s", exc)
        raise HTTPException(status_code=500, detail="Could not export the reviewed invoice ledger.") from exc


class OCRReviewApproveRequest(BaseModel):
    extracted_data: Dict[str, Any]


@router.get("/review-queue")
def list_ocr_review_queue(
    ctx: TenantContext = Depends(get_tenant_context),
    session: Session = Depends(get_db),
):
    """Lists tenant OCR documents requiring human verification (confidence < 0.75 or status='needs_review')."""
    docs = [
        doc for doc in session.scalars(
            select(LeadDocumentOCR).where(LeadDocumentOCR.organization_id == ctx.org_id)
            .order_by(LeadDocumentOCR.created_at.desc())
        )
        if service.requires_review(doc)
    ]
    return {
        "pending_count": len(docs),
        "documents": [
            {
                "id": d.id,
                "lead_id": d.lead_id,
                "filename": d.filename,
                "document_type": d.document_type,
                "ocr_confidence": d.ocr_confidence,
                "status": "needs_review",
                "extracted_data": {} if service.is_legacy_sample(d) else d.extracted_data,
                "created_at": d.created_at,
            }
            for d in docs
        ],
    }


@router.post("/documents/{doc_id}/approve-review")
def approve_ocr_review(
    doc_id: str,
    payload: OCRReviewApproveRequest,
    ctx: TenantContext = Depends(require_role("rep")),
    session: Session = Depends(get_db),
):
    """Applies human-corrected extracted_data, marks OCR document processed, and syncs lead financials."""
    doc = session.scalar(
        select(LeadDocumentOCR).where(
            LeadDocumentOCR.id == doc_id,
            LeadDocumentOCR.organization_id == ctx.org_id,
        ).with_for_update()
    )
    if not doc:
        raise HTTPException(status_code=404, detail="OCR document not found.")

    financials = None
    if service.requires_review(doc):
        try:
            doc.extracted_data = service.validate_reviewed_document(doc, payload.extracted_data)
            doc.status = "processed"
            session.flush()
            if doc.lead_id and doc.document_type == "invoice":
                financials = service.aggregate_and_update_lead_financials(session, ctx.org_id, doc.lead_id)
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc
        session.commit()

    return {
        "id": doc.id,
        "status": doc.status,
        "extracted_data": doc.extracted_data,
        "lead_id": doc.lead_id,
        "financials_updated": bool(financials and financials.get("financials_updated", True)),
    }

