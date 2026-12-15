"""AI-powered UX improvement insights generation."""

import json
import logging
from datetime import datetime, timezone, timedelta
from typing import Any

from sqlalchemy import select, func
from sqlalchemy.orm import Session

from app.analytics.models import (
    ProductAnalyticsEvent,
    ProductAnalyticsSession,
    ProductAnalyticsFormAbandonment,
)
from app.bedrock import generate_text
from app.observability import metrics

logger = logging.getLogger(__name__)


def generate_weekly_insights(db: Session, org_id: str | None = None) -> dict:
    """Generate weekly UX improvement insights using AI."""
    
    # Get last 7 days of analytics data
    end_date = datetime.now(timezone.utc)
    start_date = end_date - timedelta(days=7)
    
    # Collect metrics
    metrics = _collect_analytics_metrics(db, start_date, end_date, org_id)
    
    # Generate AI insights
    insights = _generate_ai_insights(metrics)
    
    return {
        "period": {
            "start": start_date.isoformat(),
            "end": end_date.isoformat(),
        },
        "metrics": metrics,
        "insights": insights,
        "generated_at": datetime.now(timezone.utc).isoformat(),
    }


def _collect_analytics_metrics(
    db: Session,
    start_date: datetime,
    end_date: datetime,
    org_id: str | None,
) -> dict:
    """Collect analytics metrics for AI analysis."""
    
    # Active users
    active_users = db.scalar(
        select(func.count(func.distinct(ProductAnalyticsEvent.user_id))).where(
            ProductAnalyticsEvent.created_at >= start_date,
            ProductAnalyticsEvent.created_at <= end_date,
            ProductAnalyticsEvent.user_id.isnot(None)
        )
    ) or 0
    
    # Total sessions
    total_sessions = db.scalar(
        select(func.count(func.distinct(ProductAnalyticsEvent.session_id))).where(
            ProductAnalyticsEvent.created_at >= start_date,
            ProductAnalyticsEvent.created_at <= end_date
        )
    ) or 0
    
    # Average session duration
    avg_duration = db.scalar(
        select(func.avg(ProductAnalyticsSession.active_duration)).where(
            ProductAnalyticsSession.last_active_at >= start_date,
            ProductAnalyticsSession.last_active_at <= end_date
        )
    ) or 0
    
    # Top pages by views
    top_pages = db.execute(
        select(
            ProductAnalyticsEvent.page,
            func.count().label("views"),
            func.count(func.distinct(ProductAnalyticsEvent.user_id)).label("unique_users")
        ).where(
            ProductAnalyticsEvent.event_name == "page_view",
            ProductAnalyticsEvent.created_at >= start_date,
            ProductAnalyticsEvent.created_at <= end_date
        ).group_by(ProductAnalyticsEvent.page)
        .order_by(func.count().desc())
        .limit(10)
    ).all()
    
    # Top components by interactions
    top_components = db.execute(
        select(
            ProductAnalyticsEvent.component,
            func.count().label("clicks")
        ).where(
            ProductAnalyticsEvent.event_name == "button_clicked",
            ProductAnalyticsEvent.created_at >= start_date,
            ProductAnalyticsEvent.created_at <= end_date,
            ProductAnalyticsEvent.component.isnot(None)
        ).group_by(ProductAnalyticsEvent.component)
        .order_by(func.count().desc())
        .limit(10)
    ).all()
    
    # Error counts
    error_counts = db.execute(
        select(
            ProductAnalyticsEvent.event_name,
            func.count().label("count")
        ).where(
            ProductAnalyticsEvent.event_name.in_(["javascript_error", "api_failure"]),
            ProductAnalyticsEvent.created_at >= start_date,
            ProductAnalyticsEvent.created_at <= end_date
        ).group_by(ProductAnalyticsEvent.event_name)
    ).all()
    
    # Usability issues
    rage_clicks = db.scalar(
        select(func.count()).where(
            ProductAnalyticsEvent.event_name == "rage_click",
            ProductAnalyticsEvent.created_at >= start_date,
            ProductAnalyticsEvent.created_at <= end_date
        )
    ) or 0
    
    dead_clicks = db.scalar(
        select(func.count()).where(
            ProductAnalyticsEvent.event_name == "dead_click",
            ProductAnalyticsEvent.created_at >= start_date,
            ProductAnalyticsEvent.created_at <= end_date
        )
    ) or 0
    
    # Form abandonment
    form_abandonment = db.execute(
        select(
            ProductAnalyticsFormAbandonment.form_id,
            ProductAnalyticsFormAbandonment.form_name,
            func.count().label("total"),
            func.sum(func.case((ProductAnalyticsFormAbandonment.completed == False, 1), else_=0)).label("abandoned")
        ).where(
            ProductAnalyticsFormAbandonment.created_at >= start_date,
            ProductAnalyticsFormAbandonment.created_at <= end_date
        ).group_by(
            ProductAnalyticsFormAbandonment.form_id,
            ProductAnalyticsFormAbandonment.form_name
        )
    ).all()
    
    # Slow pages
    slow_pages = db.execute(
        select(
            ProductAnalyticsEvent.page,
            func.avg((ProductAnalyticsEvent.metadata["load_time"]).astext.cast(float)).label("avg_load_time")
        ).where(
            ProductAnalyticsEvent.event_name == "page_load",
            ProductAnalyticsEvent.created_at >= start_date,
            ProductAnalyticsEvent.created_at <= end_date,
            ProductAnalyticsEvent.metadata["load_time"].isnot(None)
        ).group_by(ProductAnalyticsEvent.page)
        .order_by(func.avg((ProductAnalyticsEvent.metadata["load_time"]).astext.cast(float)).desc())
        .limit(5)
    ).all()
    
    return {
        "active_users": active_users,
        "total_sessions": total_sessions,
        "avg_session_duration_seconds": round(avg_duration, 2),
        "top_pages": [
            {"page": p.page or "/", "views": p.views, "unique_users": p.unique_users}
            for p in top_pages
        ],
        "top_components": [
            {"component": c.component, "clicks": c.clicks}
            for c in top_components
        ],
        "error_counts": {
            e.event_name: e.count for e in error_counts
        },
        "usability_issues": {
            "rage_clicks": rage_clicks,
            "dead_clicks": dead_clicks,
        },
        "form_abandonment": [
            {
                "form_id": f.form_id,
                "form_name": f.form_name or f.form_id,
                "total_submissions": f.total,
                "abandoned_count": f.abandoned,
                "abandonment_rate": round((f.abandoned / f.total * 100) if f.total > 0 else 0, 1),
            }
            for f in form_abandonment
        ],
        "slow_pages": [
            {"page": s.page or "/", "avg_load_time_seconds": round(s.avg_load_time or 0, 2)}
            for s in slow_pages
        ],
    }


def _generate_ai_insights(metrics: dict) -> list[dict]:
    """Generate AI-powered UX improvement insights."""
    
    # Prepare prompt for AI
    prompt = f"""
    You are a UX analyst analyzing product analytics data. Based on the following metrics, identify the top 5 UX improvement opportunities.
    
    Analytics Metrics (Last 7 Days):
    - Active users: {metrics['active_users']}
    - Total sessions: {metrics['total_sessions']}
    - Average session duration: {metrics['avg_session_duration_seconds']} seconds
    
    Top Pages by Views:
    {chr(10).join([f"- {p['page']}: {p['views']} views, {p['unique_users']} unique users" for p in metrics['top_pages'][:5]])}
    
    Top Components by Interactions:
    {chr(10).join([f"- {c['component']}: {c['clicks']} clicks" for c in metrics['top_components'][:5]])}
    
    Error Counts:
    {chr(10).join([f"- {k}: {v} occurrences" for k, v in metrics['error_counts'].items()])}
    
    Usability Issues:
    - Rage clicks: {metrics['usability_issues']['rage_clicks']}
    - Dead clicks: {metrics['usability_issues']['dead_clicks']}
    
    Form Abandonment:
    {chr(10).join([f"- {f['form_name']}: {f['abandonment_rate']}% abandonment rate ({f['abandoned_count']}/{f['total_submissions']})" for f in metrics['form_abandonment'][:5]])}
    
    Slow Pages:
    {chr(10).join([f"- {s['page']}: {s['avg_load_time_seconds']}s average load time" for s in metrics['slow_pages'][:5]])}
    
    Please analyze this data and provide:
    1. Top 5 UX improvement opportunities ranked by priority
    2. For each issue: priority (high/medium/low), title, description, and specific actionable recommendation
    3. Focus on actionable insights that can improve user experience, reduce friction, and increase engagement
    4. Be specific about which pages/components have issues and why
    
    Format your response as a JSON array with objects containing:
    {{
      "priority": "high" | "medium" | "low",
      "title": "Brief title of the issue",
      "description": "Detailed description of the problem with specific metrics",
      "recommendation": "Specific actionable recommendation",
      "affected_pages": ["page1", "page2"],
      "estimated_impact": "high" | "medium" | "low"
    }}
    
    Return ONLY the JSON array, no additional text.
    """
    
    try:
        response = generate_text(prompt, max_tokens=2000)
        
        # Parse JSON response
        insights_text = response.get("text", "")
        
        # Try to extract JSON from response
        json_start = insights_text.find("[")
        json_end = insights_text.rfind("]") + 1
        
        if json_start != -1 and json_end != -1:
            json_str = insights_text[json_start:json_end]
            insights = json.loads(json_str)
            metrics.record_analytics_event("insights_generated")
            return insights
        else:
            logger.warning("AI response did not contain valid JSON")
            metrics.record_analytics_error("insights_parse")
            return []
            
    except Exception as e:
        logger.error(f"Failed to generate AI insights: {e}")
        metrics.record_analytics_error("insights_generation")
        return []


def get_cached_insights(db: Session, org_id: str | None = None) -> dict | None:
    """Get cached weekly insights from Redis."""
    try:
        from app.analytics import cache
        return cache.get_cached_insights(org_id)
    except Exception as e:
        logger.warning(f"Failed to get cached insights: {e}")
    
    return None


def cache_insights(insights: dict, org_id: str | None = None) -> None:
    """Cache weekly insights in Redis."""
    try:
        from app.analytics import cache
        cache.set_cached_insights(org_id, insights)
    except Exception as e:
        logger.warning(f"Failed to cache insights: {e}")
