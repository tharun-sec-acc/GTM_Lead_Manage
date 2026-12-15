"""Durable recording â†’ transcription â†’ summary pipeline.

Stages: queued â†’ downloading â†’ stored â†’ (transcribing â†’ done | skipped) â†’
summary queued â†’ done. Files land in a tenant-isolated directory served only
through the authenticated playback endpoint. Asterisk recordings are written
by MixMonitor into a shared volume as ``<channel_uniqueid>.wav`` â€” the ARI
channel id equals the uniqueid, so ``provider_call_id`` maps directly.
"""
from __future__ import annotations

import logging
import os
import shutil
from pathlib import Path

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.telephony.models import CallRecord

logger = logging.getLogger(__name__)

_MAX_BYTES = 100 * 1024 * 1024  # 100 MB guard
_WAV_MAGIC = b"RIFF"


def monitor_dir() -> Path:
    return Path(os.getenv("ASTERISK_MONITOR_DIR",
                          "/var/spool/asterisk/monitor"))


def recordings_root() -> Path:
    return Path(os.getenv("RECORDINGS_DIR", "/recordings"))


def _org_recording_path(org_id: str, call_id: str) -> Path:
    return recordings_root() / org_id / f"{call_id}.wav"


def _looks_like_wav(path: Path) -> bool:
    try:
        with open(path, "rb") as fh:
            head = fh.read(12)
        return head[:4] == _WAV_MAGIC and head[8:12] == b"WAVE"
    except OSError:
        return False


def store_asterisk_recording(db: Session, call: CallRecord) -> bool:
    """Copy the MixMonitor WAV into tenant storage. Returns True if stored."""
    if not call.provider_call_id:
        return False
    src = monitor_dir() / f"{call.provider_call_id}.wav"
    if not src.exists():
        return False
    if src.stat().st_size > _MAX_BYTES or src.stat().st_size < 100:
        logger.warning("Recording %s failed size validation", src)
        return False
    if not _looks_like_wav(src):
        logger.warning("Recording %s is not a RIFF/WAVE file", src)
        return False
    dest = _org_recording_path(call.organization_id, call.id)
    dest.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(src, dest)
    import hashlib
    checksum = hashlib.sha256(dest.read_bytes()).hexdigest()
    call.recording_path = str(dest)
    call.recording_checksum = checksum
    call.recording_status = "stored"
    call.recording_url = f"/telephony/calls/{call.id}/recording/file"
    db.commit()
    return True


def transcribe_recording(db: Session, call: CallRecord) -> str | None:
    """Transcribe stored audio. Uses faster-whisper when installed; otherwise
    marks the call skipped â€” calling itself never depends on this."""
    if call.transcript_status in ("done", "transcribing") or not call.recording_path:
        return call.transcript
    call.transcript_status = "transcribing"
    db.commit()
    try:
        transcript = _run_transcription(call.recording_path)
    except Exception as exc:
        logger.exception("Transcription failed for call %s", call.id)
        call.transcript_status = "failed"
        db.commit()
        return None
    if transcript is None:
        call.transcript_status = "skipped"
        db.commit()
        return None
    call.transcript = transcript
    call.transcript_status = "done"
    db.commit()
    return transcript


def _run_transcription(path: str) -> str | None:
    """faster-whisper (CPU) when available. No GPU required."""
    try:
        from faster_whisper import WhisperModel  # type: ignore
    except ImportError:
        logger.info("faster-whisper not installed; transcription skipped")
        return None
    model = WhisperModel("base", device="cpu", compute_type="int8")
    segments, _info = model.transcribe(path, beam_size=5)
    return "\n".join(seg.text.strip() for seg in segments if seg.text.strip())


def summarize_call(db: Session, call: CallRecord) -> None:
    """Grounded post-call summary via the existing AI router.

    Returns structured JSON ``{"summary": "..."}`` so failures here never
    block fact extraction, which uses its own idempotent stage.
    """
    if call.summary_status in ("done", "queued") or not call.transcript:
        return
    call.summary_status = "queued"
    db.commit()
    try:
        from app.ai.service import converse_json
        result = converse_json(
            "Summarize this sales/support call transcript in <=120 words. "
            "Extract: customer requirements, objections, questions, commitments "
            "(who committed to what), and a suggested next action. "
            "Respond with JSON: {\"summary\": \"...\"}.",
            {"transcript": call.transcript[:12000]},
            org_id=call.organization_id)
        if isinstance(result, dict):
            text = str(result.get("summary") or result)
        else:
            text = str(result)
        call.ai_summary = text[:8000]
        call.summary_status = "done"
    except Exception as exc:
        logger.warning("Call summary failed for %s: %s", call.id, exc)
        call.summary_status = "failed"
    db.commit()


_FACT_TYPES = {
    "requirement", "objection", "question", "commitment",
    "product_interest", "budget", "timeline", "competitor",
    "decision_maker", "next_action",
}


def extract_call_facts(db: Session, call: CallRecord) -> int:
    """Extract structured customer facts from the transcript into
    ``customer_facts`` (status=ai_inferred, evidence-linked to this call).
    Idempotent: skips facts whose text already exists for the lead.
    Returns the number of facts written."""
    if call.fact_status in ("done", "skipped", "queued"):
        return 0
    if not call.lead_id or not call.transcript:
        call.fact_status = "skipped"
        db.commit()
        return 0
    call.fact_status = "queued"
    db.commit()
    try:
        from app.ai.service import converse_json
        from app.customer import service as customer_service
        result = converse_json(
            "Extract customer facts from this call transcript. Return JSON "
            "{\"facts\": [{\"fact_type\": one of requirement|objection|question|"
            "commitment|product_interest|budget|timeline|competitor|"
            "decision_maker|next_action, \"fact_text\": short statement, "
            "\"evidence\": verbatim transcript quote, \"confidence\": 0-1}]}. "
            "Only include facts explicitly stated by the customer. "
            "Max 10 facts.",
            {"transcript": call.transcript[:12000]},
            org_id=call.organization_id)
        facts = result.get("facts", []) if isinstance(result, dict) else []
        written = 0
        for item in facts[:10]:
            ftype = str(item.get("fact_type", "")).strip().lower()
            text = str(item.get("fact_text", "")).strip()
            if ftype not in _FACT_TYPES or not text or len(text) > 500:
                continue
            evidence = str(item.get("evidence", ""))[:1000] or None
            try:
                conf = float(item.get("confidence", 0.5))
            except (TypeError, ValueError):
                conf = 0.5
            customer_service.add_fact(
                db, call.organization_id, lead_id=call.lead_id,
                fact_type=ftype, fact_text=text,
                source_type="call_record", source_id=call.id,
                evidence=evidence, confidence=min(max(conf, 0.0), 1.0),
                status="ai_inferred")
            written += 1
        call.fact_status = "done"
        # Refresh the deterministic+AI briefing so the panel reflects the call.
        try:
            customer_service.generate_briefing(
                db, call.organization_id, call.lead_id)
        except Exception:
            logger.warning("Briefing refresh failed for call %s", call.id)
        from app.events.schemas import EventIngest
        from app.events.service import record_event
        record_event(db, call.organization_id, EventIngest(
            event_name="call.facts_extracted",
            lead_id=call.lead_id,
            properties={"call_id": call.id, "facts": written},
            idempotency_key=f"call-facts:{call.id}",
            source="telephony",
        ))
        db.commit()
        return written
    except Exception as exc:
        db.rollback()
        logger.warning("Fact extraction failed for call %s (%s)", call.id, type(exc).__name__)
        call.fact_status = "failed"
        db.commit()
        return 0


def recording_file_for_call(call: CallRecord) -> Path | None:
    """Resolve the on-disk recording for authorized playback."""
    if not call.recording_path:
        return None
    p = Path(call.recording_path)
    # Tenant isolation: path must live under this org's directory.
    expected = recordings_root() / call.organization_id
    try:
        p.resolve().relative_to(expected.resolve())
    except (ValueError, OSError):
        return None
    return p if p.exists() else None


# ------------------------------------------------------------- celery -----
from app.tasks import celery_app  # noqa: E402
from app.database import SessionLocal  # noqa: E402


@celery_app.task(name="app.telephony.recording_pipeline", bind=True,
                 max_retries=3, default_retry_delay=60)
def queue_recording_pipeline(self, call_id: str) -> dict:
    """Store recording â†’ transcribe â†’ summarize. Idempotent per call."""
    with SessionLocal() as db:
        call = db.get(CallRecord, call_id)
        if not call:
            return {"call_id": call_id, "result": "missing"}
        # Asterisk writes local files; Twilio/Vonage/Telnyx recordings are
        # downloaded with provider authentication into tenant storage.
        if call.provider == "asterisk" and call.recording_status == "none":
            call.recording_status = "downloading"
            db.commit()
            if not store_asterisk_recording(db, call):
                call.recording_status = "failed"
                db.commit()
                return {"call_id": call_id, "result": "no_recording_file"}
        elif (call.provider in ("twilio", "vonage", "telnyx")
              and call.recording_url and call.recording_status in ("none", "failed")):
            try:
                from app.telephony.recording_retrieval import retrieve_provider_recording
                retrieve_provider_recording(db, call.organization_id, call.id)
                db.refresh(call)
            except Exception as exc:
                logger.warning("Provider recording retrieval failed for %s: %s",
                               call.id, exc)
                call.recording_status = "failed"
                db.commit()
                return {"call_id": call_id, "result": "recording_download_failed"}
        if call.transcript_status == "none" and call.recording_path:
            transcribe_recording(db, call)
        db.refresh(call)
        if call.transcript:
            summarize_call(db, call)
            db.refresh(call)
        if call.transcript and call.fact_status == "none":
            extract_call_facts(db, call)
        return {"call_id": call_id, "recording": call.recording_status,
                "transcript": call.transcript_status,
                "summary": call.summary_status,
                "facts": call.fact_status}
