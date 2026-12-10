"""Business logic for tenant-owned landing pages."""
import logging
import re
import unicodedata

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.advertising.models import LeadCaptureForm
from app.advertising import service as capture_service
from app.auth.models import Organization
from app.landing.models import LandingPage, LandingPageEvent, now
from app.landing.schemas import SECTION_TYPES, LandingPageCreate, LandingPageUpdate
from app.models import Lead  # noqa: F401  (ensures leads table is mapped for joins)

logger = logging.getLogger("gtmprospecting.landing")

_SLUG_CLEAN = re.compile(r"[^a-z0-9]+")


def slugify(text: str) -> str:
    text = unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode("ascii")
    slug = _SLUG_CLEAN.sub("-", text.lower()).strip("-")
    return slug[:100] or "page"


def _unique_slug(session: Session, base: str, exclude_id: str | None = None) -> str:
    slug = base
    n = 2
    while True:
        stmt = select(LandingPage.id).where(LandingPage.slug == slug)
        if exclude_id:
            stmt = stmt.where(LandingPage.id != exclude_id)
        if session.scalar(stmt) is None:
            return slug
        slug = f"{base[:100]}-{n}"
        n += 1


def validate_sections(sections: list[dict]) -> list[dict]:
    """Keep only well-formed sections of supported types."""
    clean = []
    for section in sections or []:
        if not isinstance(section, dict):
            continue
        stype = section.get("type")
        if stype not in SECTION_TYPES:
            raise ValueError(f"Unsupported section type: {stype!r}")
        entry = {k: v for k, v in section.items() if k != "id"}
        entry["id"] = str(section.get("id") or f"{stype}-{len(clean)}")[:80]
        clean.append(entry)
    return clean[:40]


def _apply(session: Session, page: LandingPage, payload, *, creating: bool = False) -> LandingPage:
    data = payload.model_dump(exclude_unset=True) if hasattr(payload, "model_dump") else payload
    if "sections" in data and data["sections"] is not None:
        page.sections = validate_sections(data["sections"])
    for field in (
        "title", "description", "seo_title", "seo_description", "theme",
        "requires_consent", "success_message", "redirect_url", "status",
    ):
        if field in data and data[field] is not None:
            setattr(page, field, data[field])
    if "form_id" in data:
        page.form_id = data["form_id"] or None
    if creating or ("slug" in data and data["slug"]):
        raw = data.get("slug") or slugify(page.title or "page")
        raw = slugify(raw)
        page.slug = _unique_slug(session, raw, exclude_id=None if creating else page.id)
    return page


def create_page(session: Session, org_id: str, payload: LandingPageCreate) -> LandingPage:
    page = LandingPage(organization_id=org_id)
    _apply(session, page, payload, creating=True)
    session.add(page)
    session.commit()
    session.refresh(page)
    return page


def get_page(session: Session, org_id: str, page_id: str) -> LandingPage | None:
    return session.scalar(
        select(LandingPage).where(LandingPage.id == page_id, LandingPage.organization_id == org_id)
    )


def list_pages(session: Session, org_id: str, status: str | None = None) -> list[LandingPage]:
    stmt = select(LandingPage).where(LandingPage.organization_id == org_id)
    if status:
        stmt = stmt.where(LandingPage.status == status)
    return list(session.scalars(stmt.order_by(LandingPage.updated_at.desc())).all())


def update_page(session: Session, org_id: str, page_id: str, payload: LandingPageUpdate) -> LandingPage | None:
    page = get_page(session, org_id, page_id)
    if page is None:
        return None
    _apply(session, page, payload)
    session.commit()
    session.refresh(page)
    return page


def set_status(session: Session, org_id: str, page_id: str, status: str) -> LandingPage | None:
    page = get_page(session, org_id, page_id)
    if page is None:
        return None
    page.status = status
    session.commit()
    session.refresh(page)
    return page


def delete_page(session: Session, org_id: str, page_id: str) -> bool:
    page = get_page(session, org_id, page_id)
    if page is None:
        return False
    page.status = "archived"
    session.commit()
    return True


def duplicate_page(session: Session, org_id: str, page_id: str) -> LandingPage | None:
    src = get_page(session, org_id, page_id)
    if src is None:
        return None
    copy = LandingPage(
        organization_id=org_id,
        slug=_unique_slug(session, slugify(src.slug)),
        title=f"{src.title} (copy)",
        status="draft",
        description=src.description,
        sections=src.sections,
        seo_title=src.seo_title,
        seo_description=src.seo_description,
        theme=src.theme,
        form_id=src.form_id,
        requires_consent=src.requires_consent,
        success_message=src.success_message,
        redirect_url=src.redirect_url,
    )
    session.add(copy)
    session.commit()
    session.refresh(copy)
    return copy


def page_stats(session: Session, org_id: str, page_id: str) -> dict | None:
    page = get_page(session, org_id, page_id)
    if page is None:
        return None
    rows = session.execute(
        select(LandingPageEvent.event_type, func.count())
        .where(LandingPageEvent.page_id == page_id, LandingPageEvent.organization_id == org_id)
        .group_by(LandingPageEvent.event_type)
    ).all()
    return {
        "page_id": page.id,
        "slug": page.slug,
        "status": page.status,
        "view_count": page.view_count,
        "submission_count": page.submission_count,
        "events": {etype: count for etype, count in rows},
    }


# ------------------------------- public side -------------------------------


def get_public_page(session: Session, slug: str) -> tuple[LandingPage, Organization, LeadCaptureForm | None] | None:
    page = session.scalar(
        select(LandingPage).where(LandingPage.slug == slug, LandingPage.status == "published")
    )
    if page is None:
        return None
    org = session.get(Organization, page.organization_id)
    if org is None:
        return None
    form = session.get(LeadCaptureForm, page.form_id) if page.form_id else None
    if form is not None and (not form.is_active or form.organization_id != page.organization_id):
        form = None
    return page, org, form


def public_payload(page: LandingPage, form: LeadCaptureForm | None) -> dict:
    form_payload = None
    if form is not None:
        form_payload = {
            "fields": form.fields or [],
            "requires_consent": form.requires_consent,
            "consent_text": form.consent_text,
            "success_message": form.success_message or page.success_message,
            "redirect_url": form.redirect_url or page.redirect_url,
        }
    return {
        "slug": page.slug,
        "title": page.title,
        "description": page.description,
        "sections": page.sections or [],
        "seo_title": page.seo_title or page.title,
        "seo_description": page.seo_description or page.description,
        "theme": page.theme or {},
        "form": form_payload,
        "requires_consent": page.requires_consent if form is None else form.requires_consent,
        "success_message": page.success_message or (form.success_message if form else None),
        "redirect_url": page.redirect_url or (form.redirect_url if form else None),
    }


def record_event(
    session: Session,
    page: LandingPage,
    event_type: str,
    *,
    label: str | None = None,
    utm: dict | None = None,
    referrer: str | None = None,
) -> LandingPageEvent:
    event = LandingPageEvent(
        organization_id=page.organization_id,
        page_id=page.id,
        event_type=event_type,
        label=label,
        utm=utm or {},
        referrer=referrer,
    )
    session.add(event)
    if event_type == "view":
        page.view_count = (page.view_count or 0) + 1
    elif event_type == "submit":
        page.submission_count = (page.submission_count or 0) + 1
    session.commit()
    session.refresh(event)
    return event


def submit_landing_form(session: Session, page: LandingPage, org: Organization, form, data) -> dict:
    """Route a public landing-page submission into the shared capture pipeline."""
    from app.config import settings

    if not settings.advertising_enabled:
        from fastapi import HTTPException, status

        raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, "Lead capture is disabled.")

    if (data.honeypot or "").strip():
        return {"status": "accepted", "message": "Thanks."}

    requires_consent = form.requires_consent if form is not None else page.requires_consent
    if requires_consent and not data.consent:
        from fastapi import HTTPException, status

        raise HTTPException(
            status.HTTP_400_BAD_REQUEST,
            "Consent is required before we can contact you.",
        )
    if not (data.email or data.phone):
        from fastapi import HTTPException, status

        raise HTTPException(
            status.HTTP_400_BAD_REQUEST,
            "Please provide an email address or a phone number.",
        )

    utm = data.utm.model_dump(exclude_none=True) if data.utm else {}
    submission = capture_service.record_submission(
        session,
        org,
        provider="website",
        fields={
            "name": data.name,
            "email": data.email,
            "phone": data.phone,
            "company": data.company,
            "message": data.message,
        },
        form=form,
        campaign_external_id=data.campaign_id,
        campaign_name=utm.get("utm_campaign"),
        utm=utm,
        landing_page=f"/p/{page.slug}",
        referrer=data.referrer,
        source="landing_page",
        payload=data.model_dump(),
    )
    if submission.status == "accepted":
        record_event(
            session,
            page,
            "submit",
            utm=utm,
            referrer=data.referrer,
        )
    message = (
        form.success_message if form is not None and form.success_message else page.success_message
    ) or "Thanks — we will be in touch."
    redirect = (form.redirect_url if form is not None and form.redirect_url else page.redirect_url)
    return {
        "status": submission.status,
        "message": message,
        "redirect_url": redirect,
    }
