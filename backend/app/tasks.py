import logging
from datetime import timedelta

from celery import Celery
from kombu import Queue
from sqlalchemy import select, update

from app.config import settings
from app.database import SessionLocal
from app.imports import process_batch
from app.models import Batch, Campaign, EmailMessage, EmailReply, Enrollment, MailboxState, now
from app.mailbox import lock_mail_workflow, poll_mailbox
from app.mailer import claim, send_claimed
from app import bedrock
from app.reply_actions import apply_classification
from app.tenancy import bind_tenant

logger = logging.getLogger(__name__)
celery_app = Celery("prospecting", broker=settings.redis_url)

from app.telemetry import init_telemetry, instrument_celery

import os as _os

# Honor OTEL_SERVICE_NAME: this module is also imported by the API process
# (via company_intelligence routes), so a hardcoded worker name would
# mislabel API telemetry. Compose sets the correct name per service.
init_telemetry(service_name=_os.getenv("OTEL_SERVICE_NAME") or "insightpilots-worker")
instrument_celery(celery_app)
celery_app.conf.update(
    # Plain workers consume every queue, including legacy jobs already on celery.
    task_queues=tuple(Queue(name, routing_key=name) for name in (
        "celery", "critical", "communications", "imports", "research", "media", "automation", "analytics",
    )),
    task_routes={
        "app.tasks.resume_delays": {"queue": "automation"},
        "app.tasks.dispatch_customer_events": {"queue": "critical"},
        "app.tasks.deliver_customer_event": {"queue": "automation"},
        "app.tasks.dispatch_domain_events": {"queue": "critical"},
        "app.tasks.cleanup_expired_booking_reservations_task": {"queue": "critical"},
        "app.tasks.zoho_token_refresh_task": {"queue": "critical"},
        "app.tasks.import_batch": {"queue": "imports"},
        "app.company_intelligence.run_research": {"queue": "research"},
        "app.tasks.run_market_suggestions": {"queue": "research"},
        "app.tasks.crawl_market_sources_task": {"queue": "research"},
        "app.telephony.recording_pipeline": {"queue": "media"},
        "app.tasks.sync_meeting_artifacts_task": {"queue": "media"},
        "app.tasks.send_due_mail": {"queue": "communications"},
        "app.tasks.classify_replies": {"queue": "communications"},
        "app.tasks.sync_single_connected_mailbox": {"queue": "communications"},
        # Analytics tasks
        "app.tasks.aggregate_analytics_daily": {"queue": "analytics"},
        "app.tasks.cleanup_analytics_events": {"queue": "analytics"},
        "app.tasks.generate_weekly_insights": {"queue": "analytics"},
    },
    task_acks_late=True,
    worker_prefetch_multiplier=1,
    # Phase 3: Resource management and workload isolation
    worker_max_tasks_per_child=1000,  # Restart worker after 1000 tasks to prevent memory leaks
    worker_max_memory_per_child=512000,  # 512MB memory limit per worker child (in KB)
    task_time_limit=3600,  # 1 hour hard limit for any task
    task_soft_time_limit=3300,  # 55 minutes soft limit (allows graceful shutdown)
    # Queue-specific concurrency limits
    worker_concurrency=4,  # Default concurrency per worker
    # Task retry configuration
    task_default_retry_delay=60,  # 1 minute default retry delay
    task_max_retries=3,  # Max 3 retries by default
    # Beat schedule with resource-aware intervals
    beat_schedule={
        "measure-backlog": {"task": "app.tasks.measure_backlog", "schedule": 60.0},
        "resume-workflow-delays": {"task": "app.tasks.resume_delays", "schedule": 30.0},
        "dispatch-customer-events": {"task": "app.tasks.dispatch_customer_events", "schedule": 10.0},
        "dispatch-domain-events": {"task": "app.tasks.dispatch_domain_events", "schedule": 15.0},
        "dispatch-market-suggestions": {"task": "app.tasks.dispatch_market_suggestions", "schedule": 30.0},
        "dispatch-pending-imports": {"task": "app.tasks.dispatch_pending", "schedule": 10.0},
        "poll-inbox": {"task": "app.tasks.poll_inbox", "schedule": 30.0},
        "dispatch-due-mail": {"task": "app.tasks.dispatch_due_mail", "schedule": 30.0},
        "classify-replies": {"task": "app.tasks.classify_replies", "schedule": 60.0},
        "poll-meeting-artifacts": {"task": "app.tasks.poll_meeting_artifacts", "schedule": 300.0},
        "cleanup-expired-booking-reservations": {"task": "app.tasks.cleanup_expired_booking_reservations_task", "schedule": 60.0},
        "zoho-outbound-sync": {"task": "app.tasks.zoho_outbound_sync_task", "schedule": 120.0},
        "zoho-inbound-sync": {"task": "app.tasks.zoho_inbound_sync_task", "schedule": 300.0},
        "zoho-token-refresh": {"task": "app.tasks.zoho_token_refresh_task", "schedule": 900.0},
        "crawl-market-sources": {"task": "app.tasks.crawl_market_sources_task", "schedule": 300.0},
        "sync-connected-mailboxes": {"task": "app.tasks.sync_connected_mailboxes", "schedule": 60.0},
        # Analytics tasks - run during low-traffic hours
        "aggregate-analytics-daily": {"task": "app.tasks.aggregate_analytics_daily", "schedule": 3600.0},  # Every hour
        "cleanup-analytics-events": {"task": "app.tasks.cleanup_analytics_events", "schedule": 86400.0},  # Daily
        "generate-weekly-insights": {"task": "app.tasks.generate_weekly_insights", "schedule": 604800.0},  # Weekly
    },
)


@celery_app.task(name="app.tasks.ping")
def ping_task() -> str:
    return "pong"


@celery_app.task(name="app.tasks.dispatch_pending")
def dispatch_pending():
    with SessionLocal() as session:
        ids = session.scalars(select(Batch.id).where(Batch.status == "pending").limit(100)).all()
    for batch_id in ids:
        import_batch.delay(batch_id)


@celery_app.task(name="app.tasks.import_batch")
def import_batch(batch_id: str):
    try:
        with SessionLocal.begin() as session:
            # Bind tenant context for the batch's organization
            batch = session.get(Batch, batch_id)
            if batch and batch.organization_id:
                bind_tenant(session, batch.organization_id)
            process_batch(session, batch_id)
    except Exception:
        logger.exception("Import failed for batch %s", batch_id)
        with SessionLocal.begin() as session:
            batch = session.get(Batch, batch_id)
            if batch and batch.status == "pending":
                batch.status = "failed"
                batch.error = "Import failed. Check worker logs and retry."
        raise


@celery_app.task(name="app.tasks.poll_inbox")
def poll_inbox():
    if settings.environment.lower() == "production" or not settings.gmail_address or not settings.gmail_app_password:
        return
    try:
        with SessionLocal.begin() as session:
            poll_mailbox(session)
    except RuntimeError as exc:
        logger.warning("Inbox polling failed: %s", exc)
        with SessionLocal.begin() as session:
            state = session.get(MailboxState, 1)
            if state is None:
                state = MailboxState(id=1, last_uid=0)
                session.add(state)
            state.last_error = str(exc)
            state.last_success_at = None


@celery_app.task(name="app.tasks.dispatch_due_mail")
def dispatch_due_mail():
    if not settings.mail_send_enabled:
        return
    with SessionLocal.begin() as session:
        lock_mail_workflow(session)
        session.execute(update(EmailMessage).where(
            EmailMessage.status == "sending", EmailMessage.attempted_at < now() - timedelta(minutes=10),
        ).values(status="unknown", last_error="Send attempt interrupted. Reconcile before retrying."))
        ids = session.scalars(select(EmailMessage.id).join(Enrollment).join(Campaign).where(
            EmailMessage.status == "approved", EmailMessage.due_at <= now(),
            Campaign.status == "active", Enrollment.status == "active",
            Enrollment.reply_blocked.is_(False) | EmailMessage.manual_reply.is_(True),
            (EmailMessage.step_number == 0) | EmailMessage.manual_reply.is_(True)
            | (Campaign.mode != "automatic") | Campaign.sequence_approved_at.is_not(None),
        ).order_by(EmailMessage.due_at, EmailMessage.id).limit(100)).all()
    for message_id in ids:
        send_due_mail.delay(message_id)


@celery_app.task(name="app.tasks.send_due_mail")
def send_due_mail(message_id: str):
    if claim(message_id):
        # Bind tenant context for the message's organization
        with SessionLocal() as session:
            message = session.get(EmailMessage, message_id)
            if message and message.organization_id:
                bind_tenant(session, message.organization_id)
        send_claimed(message_id)


@celery_app.task(name="app.tasks.classify_replies")
def classify_replies():
    from app.ai import service as ai_service
    if not ai_service.provider_configured():
        return
    with SessionLocal() as session:
        replies = session.scalars(select(EmailReply).where(
            EmailReply.enrollment_id.is_not(None), EmailReply.classification.is_(None)
        ).limit(25)).all()
        pending = [(reply.id, reply.body, reply.organization_id) for reply in replies]
    for reply_id, body, org_id in pending:
        try:
            with SessionLocal() as session:
                if org_id:
                    bind_tenant(session, org_id)
                classification = bedrock.classify_reply(body, session=session, org_id=org_id)
        except RuntimeError as exc:
            logger.warning("Reply classification failed for %s: %s", reply_id, exc)
            continue
        with SessionLocal.begin() as session:
            if org_id:
                bind_tenant(session, org_id)
            lock_mail_workflow(session)
            reply = session.get(EmailReply, reply_id)
            if not reply or reply.classification is not None:
                continue
            apply_classification(session, reply, classification)


@celery_app.task(name="app.company_intelligence.run_research")
def run_company_research(job_id: str):
    from sqlalchemy import select

    from app.company_intelligence.orchestrator import run_research_job
    from app.company_intelligence.models import ResearchAgentRun, ResearchJob

    try:
        return run_research_job(job_id)
    except Exception:
        logger.exception("Company intelligence job failed unexpectedly: %s", job_id)
        with SessionLocal.begin() as session:
            job = session.get(ResearchJob, job_id)
            if job and job.status not in {"cancelled", "completed"}:
                job.status, job.stage, job.error, job.finished_at = (
                    "failed", "worker_error", "Research encountered an internal worker error. See worker logs.", now()
                )
                for run in session.scalars(select(ResearchAgentRun).where(
                    ResearchAgentRun.job_id == job_id, ResearchAgentRun.status == "running"
                )):
                    run.status, run.error, run.finished_at = (
                        "failed", "Research encountered an internal worker error.", now()
                    )
        return {"status": "failed"}


@celery_app.task(name="app.tasks.sync_meeting_artifacts_task")
def sync_meeting_artifacts_task(meeting_id: str):
    from app.meetings.models import Meeting
    from app.meetings.service import meeting_service

    try:
        with SessionLocal.begin() as session:
            result = meeting_service.sync_meeting_artifacts(session, meeting_id)
        
        # If no analysis exists, run Bedrock AI analysis automatically
        with SessionLocal.begin() as session:
            meeting = session.get(Meeting, meeting_id)
            if meeting and not meeting.analysis:
                try:
                    meeting_service.analyze_meeting(session, meeting_id)
                except Exception as e:
                    logger.info("Automatic analysis for meeting %s skipped or postponed: %s", meeting_id, e)
        return result
    except Exception as exc:
        logger.warning("Failed to sync meeting artifacts for %s: %s", meeting_id, exc)
        return {"status": "failed", "error": str(exc)}


@celery_app.task(name="app.tasks.poll_meeting_artifacts")
def poll_meeting_artifacts():
    from sqlalchemy import or_
    from app.meetings.models import Meeting

    cutoff = now() - timedelta(days=2)
    with SessionLocal() as session:
        meetings = session.scalars(
            select(Meeting).where(
                Meeting.status.in_(["scheduled", "in_progress", "completed"]),
                or_(
                    Meeting.scheduled_start >= cutoff,
                    Meeting.created_at >= cutoff,
                ),
            ).limit(20)
        ).all()
        meeting_ids = [m.id for m in meetings]

    for mid in meeting_ids:
        sync_meeting_artifacts_task.delay(mid)


@celery_app.task(name="app.tasks.cleanup_expired_booking_reservations_task")
def cleanup_expired_booking_reservations_task():
    from app.booking.tasks.booking_tasks import cleanup_expired_booking_reservations_sync
    return cleanup_expired_booking_reservations_sync()


@celery_app.task(name="app.tasks.zoho_outbound_sync_task")
def zoho_outbound_sync_task():
    from app.zoho.tasks import zoho_outbound_sync_task as task_impl
    return task_impl()


@celery_app.task(name="app.tasks.zoho_inbound_sync_task")
def zoho_inbound_sync_task():
    from app.zoho.tasks import zoho_inbound_sync_task as task_impl
    return task_impl()


@celery_app.task(name="app.tasks.zoho_token_refresh_task")
def zoho_token_refresh_task():
    from app.zoho.tasks import zoho_token_refresh_task as task_impl
    return task_impl()


@celery_app.task(name="app.tasks.crawl_market_sources_task")
def crawl_market_sources_task():
    from app.market_intelligence.tasks import crawl_due_market_sources
    return crawl_due_market_sources(max_sources=4)


@celery_app.task(name="app.tasks.sync_connected_mailboxes")
def sync_connected_mailboxes():
    """
    Periodic task: Iterate across all active OAuth-connected mailboxes
    (Google Gmail and Microsoft Outlook) for all customer organizations,
    fetch new incoming messages, detect customer replies, and update GTM leads.
    """
    from app.auth.models import OAuthConnection

    with SessionLocal() as session:
        connections = session.scalars(
            select(OAuthConnection).where(
                OAuthConnection.provider.in_(["google", "microsoft"]),
                OAuthConnection.status == "connected",
            )
        ).all()
        conn_ids = [c.id for c in connections]

    for conn_id in conn_ids:
        sync_single_connected_mailbox.delay(conn_id)


@celery_app.task(name="app.tasks.sync_single_connected_mailbox")
def sync_single_connected_mailbox(conn_id: str):
    """Sync inbox for a single OAuthConnection with isolated transaction."""
    from app.auth.models import OAuthConnection
    from app.email_provider import get_email_provider

    try:
        with SessionLocal.begin() as session:
            conn = session.get(OAuthConnection, conn_id)
            if not conn or conn.status != "connected":
                return
            provider = get_email_provider(conn)
            res = provider.sync_inbox(session, max_messages=25)
            logger.info("Synced mailbox %s (%s): %s", conn.account_email, conn.provider, res)
            return res
    except Exception as exc:
        logger.warning("Error syncing mailbox %s: %s", conn_id, exc)
        return {"error": str(exc)}






@celery_app.task(name="app.tasks.run_market_suggestions")
def run_market_suggestions(run_id: str):
    from app.market_suggestions.service import process_run

    process_run(run_id)


@celery_app.task(name="app.tasks.dispatch_market_suggestions")
def dispatch_market_suggestions():
    from sqlalchemy import and_, or_

    from app.market_suggestions.models import MarketSuggestionRun
    from app.market_suggestions.service import RUN_LEASE

    with SessionLocal() as session:
        ids = session.scalars(select(MarketSuggestionRun.id).where(
            or_(MarketSuggestionRun.status == "queued", and_(
                MarketSuggestionRun.status == "running",
                MarketSuggestionRun.updated_at < now() - RUN_LEASE,
            )),
        ).order_by(MarketSuggestionRun.updated_at).limit(10)).all()
    for run_id in ids:
        run_market_suggestions.delay(run_id)


# ---------------------------------------------------------------------------
# Telemetry: bounded per-task duration + outcome metrics.
# Task IDs are deliberately NOT metric labels (cardinality) — they stay in
# the CeleryInstrumentor traces.
# ---------------------------------------------------------------------------
import time as _obs_time

from celery.signals import task_failure, task_postrun, task_prerun, task_retry

from app.observability.metrics import record_task_outcome

_task_started_at: dict[str, float] = {}


def _obs_task_name(sender) -> str:
    name = getattr(sender, "name", None) or "unknown"
    # Bound the label space: strip module path to the final task segment.
    return name.rsplit(".", 1)[-1][:64]


@task_prerun.connect
def _obs_prerun(sender=None, task_id=None, **_kw):
    if task_id:
        _task_started_at[task_id] = _obs_time.monotonic()


def _obs_finish(sender, task_id, outcome):
    started = _task_started_at.pop(task_id, None) if task_id else None
    duration = _obs_time.monotonic() - started if started is not None else 0.0
    record_task_outcome(_obs_task_name(sender), outcome, duration)


@task_postrun.connect
def _obs_postrun(sender=None, task_id=None, state=None, **_kw):
    outcome = {"SUCCESS": "success", "FAILURE": "failure"}.get(str(state or "").upper(), "success")
    _obs_finish(sender, task_id, outcome)


@task_failure.connect
def _obs_failure(sender=None, task_id=None, **_kw):
    _obs_finish(sender, task_id, "failure")


@task_retry.connect
def _obs_retry(sender=None, task_id=None, **_kw):
    _obs_finish(sender, task_id, "retry")


# Register telephony pipeline tasks with the worker.
import app.telephony.recording_pipeline  # noqa: E402,F401


@celery_app.task(name="app.tasks.dispatch_customer_events")
def dispatch_customer_events():
    from app.events.delivery import publish
    return publish(deliver_customer_event.delay)


@celery_app.task(name="app.tasks.deliver_customer_event", reject_on_worker_lost=True)
def deliver_customer_event(event_id: str, lease: str):
    from app.events.delivery import consume
    return consume(event_id, lease)


@celery_app.task(name="app.tasks.resume_delays")
def resume_delays():
    from app.automation.models import WorkflowExecution
    from app.automation.service import resume_due_execution

    with SessionLocal() as session:
        ids = session.scalars(select(WorkflowExecution.id).where(
            WorkflowExecution.status == "waiting_delay",
            WorkflowExecution.next_step_at <= now(),
        ).order_by(WorkflowExecution.next_step_at, WorkflowExecution.id).limit(50)).all()
    resumed = 0
    for execution_id in ids:
        try:
            with SessionLocal.begin() as session:
                # Bind tenant context for the execution's organization
                execution = session.get(WorkflowExecution, execution_id)
                if execution and execution.organization_id:
                    bind_tenant(session, execution.organization_id)
                resumed += int(resume_due_execution(session, execution_id))
        except Exception as exc:
            logger.error("Delay resume failed for %s (%s)", execution_id, type(exc).__name__)
    return resumed


@celery_app.task(name="app.tasks.measure_backlog")
def measure_backlog():
    from redis import Redis
    from app.events.delivery import backlog
    from app.observability import metrics

    with SessionLocal() as session:
        counts, overdue = backlog(session)
    for state, count in counts.items():
        metrics.workflow_delivery_count.set(count, {"state": state})
    metrics.workflow_delivery_overdue.set(overdue)
    names = sorted(celery_app.amqp.queues)
    with Redis.from_url(settings.redis_url, socket_timeout=2, socket_connect_timeout=2) as client:
        with client.pipeline(transaction=False) as pipeline:
            for name in names:
                pipeline.llen(name)
            depths = pipeline.execute()
    for name, depth in zip(names, depths):
        metrics.celery_queue_depth.set(depth, {"queue": name})
    metrics.workflow_delivery_sample.set(_obs_time.time())
    return counts


@celery_app.task(name="app.tasks.dispatch_domain_events")
def dispatch_domain_events():
    """Dispatch pending domain events to registered consumers."""
    from app.events.dispatcher import dispatch_pending_events
    
    # Example consumer - in practice, you'd have multiple consumers
    # for different event types
    def handle_domain_event(session, event):
        """Handle a domain event."""
        # This is a placeholder - in practice, you'd route to specific handlers
        # based on event.event_type
        logger.info(f"Processing domain event {event.event_id} of type {event.event_type}")
        
        # Example: Handle lead.created events
        if event.event_type == "lead.created":
            # Trigger CRM workflows, send notifications, etc.
            pass
        elif event.event_type == "deal.won":
            # Trigger project creation, invoice generation, etc.
            pass
    
    return dispatch_pending_events(
        consumer_name="default_consumer",
        handler=handle_domain_event,
        limit=50,
    )


# ============================================================================
# User Behavior Analytics Tasks
# ============================================================================

@celery_app.task(name="app.tasks.aggregate_analytics_daily")
def aggregate_analytics_daily():
    """Aggregate daily analytics statistics from raw events."""
    from app.analytics.service import aggregate_daily_stats
    
    with SessionLocal() as session:
        try:
            pages_aggregated = aggregate_daily_stats(session)
            logger.info(f"Aggregated analytics for {pages_aggregated} pages")
            return {"status": "success", "pages_aggregated": pages_aggregated}
        except Exception as e:
            logger.error(f"Analytics aggregation failed: {e}")
            session.rollback()
            raise


@celery_app.task(name="app.tasks.cleanup_analytics_events")
def cleanup_analytics_events():
    """Clean up old analytics events based on retention policy."""
    from app.analytics.service import cleanup_old_events
    
    with SessionLocal() as session:
        try:
            deleted_count = cleanup_old_events(session, retention_days=90)
            logger.info(f"Cleaned up {deleted_count} old analytics events")
            return {"status": "success", "deleted_count": deleted_count}
        except Exception as e:
            logger.error(f"Analytics cleanup failed: {e}")
            session.rollback()
            raise


@celery_app.task(name="app.tasks.generate_weekly_insights")
def generate_weekly_insights():
    """Generate weekly UX improvement insights using AI."""
    from app.analytics.service import get_dashboard_overview
    from app.bedrock import generate_text
    
    with SessionLocal() as session:
        try:
            # Get last 7 days of analytics
            dashboard_data = get_dashboard_overview(session, None, days=7)
            
            # Prepare summary for AI
            summary = f"""
            Weekly Product Analytics Summary:
            - Active users: {dashboard_data['active_users']}
            - Total sessions: {dashboard_data['total_sessions']}
            - Average session duration: {dashboard_data['avg_session_duration']} seconds
            - Returning users: {dashboard_data['returning_users_pct']}%
            
            Top Pages:
            {chr(10).join([f"- {p['page']}: {p['views']} views, {p['unique_users']} users" for p in dashboard_data['top_pages'][:5]])}
            
            Usability Issues:
            {chr(10).join([f"- {issue['description']} ({issue['count']} occurrences)" for issue in dashboard_data['usability_issues']])}
            
            Errors:
            {chr(10).join([f"- {e['error_name']}: {e['count']} occurrences" for e in dashboard_data['errors']])}
            """
            
            # Generate AI insights
            prompt = f"""
            Based on the following product analytics data, identify the top 3 UX improvement opportunities.
            Focus on actionable insights that can improve user experience, reduce friction, and increase engagement.
            Provide specific recommendations for each issue.
            
            {summary}
            
            Format your response as a JSON array with objects containing:
            - priority: "high", "medium", or "low"
            - title: Brief title of the issue
            - description: Detailed description of the problem
            - recommendation: Specific actionable recommendation
            """
            
            try:
                ai_response = generate_text(prompt, max_tokens=1000)
                insights = ai_response.get("text", "")
                
                # Store insights (could be stored in database or sent via notification)
                logger.info(f"Generated weekly insights: {insights[:200]}...")
                
                return {
                    "status": "success",
                    "insights": insights,
                }
            except Exception as ai_error:
                logger.error(f"AI insight generation failed: {ai_error}")
                return {
                    "status": "partial",
                    "error": str(ai_error),
                }
                
        except Exception as e:
            logger.error(f"Weekly insights generation failed: {e}")
            session.rollback()
            raise
