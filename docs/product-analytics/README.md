# Product Analytics - User Behavior Tracking

## Overview

Product Analytics is an internal module for tracking user behavior, understanding feature usage, identifying UX issues, and generating AI-powered improvement insights. It is designed to be privacy-first, scalable, and cost-efficient.

## Architecture

### Components

1. **Frontend Tracking** (`frontend/lib/analytics.ts`)
   - Event batching (5-second intervals)
   - Session management
   - Consent management
   - Privacy controls (no password/keystroke tracking)
   - Heatmap tracking (clicks, scrolls, rage/dead clicks)
   - Form abandonment detection
   - Performance monitoring

2. **Backend API** (`backend/app/analytics/`)
   - Event ingestion endpoint (`POST /analytics/track`)
   - Dashboard queries (admin-only)
   - Heatmap data endpoints
   - Session replay storage (opt-in)
   - AI-powered insights generation

3. **Database** (7 tables)
   - `product_analytics_events` - Raw event storage
   - `product_analytics_sessions` - Session tracking
   - `product_analytics_daily` - Daily aggregates
   - `product_analytics_preferences` - User privacy preferences
   - `product_analytics_heatmaps` - Click/scroll heatmap data
   - `product_analytics_form_abandonment` - Form abandonment tracking
   - `product_analytics_session_replays` - Session replay (opt-in, encrypted)

4. **Caching** (Redis)
   - Dashboard overview (5-minute TTL)
   - Pages/components stats (10-minute TTL)
   - Session stats (10-minute TTL)
   - Error stats (5-minute TTL)
   - AI insights (7-day TTL)

5. **Background Jobs** (Celery)
   - `aggregate_analytics_daily` - Hourly aggregation
   - `cleanup_analytics_events` - Daily cleanup (90-day retention)
   - `generate_weekly_insights` - Weekly AI insights

6. **Monitoring** (OpenTelemetry)
   - Event tracking metrics
   - Cache hit/miss metrics
   - Aggregation duration metrics
   - Error tracking

## Privacy & Compliance

### Data Collection

✅ **Collected:**
- Page views and navigation paths
- Button clicks and feature usage
- Session duration and active time
- Device/browser/OS information
- Scroll depth and heatmap data
- Form abandonment (field counts, not content)
- JavaScript errors and API failures
- Page load performance

❌ **Never Collected:**
- Passwords or credentials
- Keystrokes or form input content
- Customer business data
- Authentication tokens
- Personal identifiable information (PII)
- Clipboard contents
- Private messages

### Consent Management

- Consent banner shown on first visit
- Users can opt-in/out via Settings
- Session replay requires explicit opt-in
- All preferences stored in `product_analytics_preferences` table
- LocalStorage backup for offline consent state

### Data Retention

- Raw events: 90 days
- Sessions: 90 days
- Daily aggregates: Indefinite (anonymized)
- Session replays: 30 days (auto-expire)
- Heatmap data: 90 days
- Form abandonment: 90 days

## API Endpoints

### Public Endpoints (No Auth Required)

- `POST /analytics/track` - Track batched events
- `POST /analytics/heatmap` - Track heatmap events

### Authenticated Endpoints (User)

- `GET /analytics/preferences` - Get user preferences
- `PUT /analytics/preferences` - Update user preferences

### Admin Endpoints (Admin/Owner Only)

- `GET /analytics/dashboard` - Dashboard overview
- `GET /analytics/pages` - Top pages and components
- `GET /analytics/sessions` - Session statistics
- `GET /analytics/errors` - Error events
- `GET /analytics/forms` - Form abandonment stats
- `GET /analytics/heatmap/{page}` - Heatmap data for page
- `GET /analytics/replay/{session_id}` - Session replay data
- `GET /analytics/insights/weekly` - AI-generated insights
- `POST /analytics/insights/generate` - Manually generate insights
- `POST /analytics/aggregate` - Manually trigger aggregation
- `POST /analytics/cleanup` - Manually trigger cleanup
- `GET /analytics/health` - System health check

## Frontend Integration

### Automatic Tracking

The analytics system automatically tracks:
- Page views on route changes
- Button clicks on elements with `data-track` attribute
- Scroll depth (25%, 50%, 75%, 100% milestones)
- Rage clicks (3+ rapid clicks on same element)
- Dead clicks (clicks on non-interactive elements)
- Form abandonment (fields completed vs total)
- JavaScript errors and unhandled rejections
- API failures (via error boundaries)
- Page load performance

### Manual Tracking

Components can manually track events:

```typescript
import { getAnalytics } from "../lib/analytics";

const analytics = getAnalytics();

// Track custom event
analytics.track("feature_used", {
  feature: "export_csv",
  module: "analytics",
});

// Track button click (automatic via data-track)
<button data-track="export_csv" data-module="analytics">
  Export CSV
</button>

// Track form abandonment (automatic)
<form data-form-name="lead_creation">
  {/* form fields */}
</form>
```

## Data Flow

```
User Action → Frontend Tracker → Event Queue → Batch (5s) → API → Database
                                                        ↓
                                              Redis Cache ← Dashboard Query
                                                        ↓
                                              Celery Aggregation → Daily Stats
                                                        ↓
                                              AI Insights Generation → Weekly Report
```

## Scalability Considerations

### Event Ingestion

- **Batching:** Events batched every 5 seconds or 100 events
- **Idempotency:** Client-generated event IDs prevent duplicates
- **Rate Limiting:** Max 50 events per batch, max 100 queue size
- **Sampling:** High-frequency events can be sampled (future enhancement)

### Database

- **Indexing:** Composite indexes on (created_at, event_name, page)
- **Partitioning:** Consider time-based partitioning for events table (future)
- **Connection Pooling:** SQLAlchemy connection pool with 20 connections
- **Query Optimization:** Dashboard queries use aggregated daily stats when available

### Caching

- **Redis:** All dashboard queries cached with appropriate TTLs
- **Cache Warming:** Aggregation job invalidates cache after completion
- **Cache Stampede Protection:** Consider implementing request coalescing (future)

### Background Jobs

- **Queue Isolation:** Analytics tasks routed to dedicated `analytics` queue
- **Resource Limits:** 512MB memory limit, 1-hour task timeout
- **Retry Logic:** Exponential backoff with jitter
- **Circuit Breaker:** Prevents cascading failures

## Cost Optimization

### Storage

- **Retention Policy:** 90-day retention for raw events
- **Aggregation:** Daily aggregates reduce query load
- **Compression:** Consider JSONB compression for metadata (future)

### Compute

- **Batching:** Reduces API calls by 95%+
- **Caching:** Reduces database queries by 80%+
- **Async Processing:** All heavy processing in Celery workers
- **Sampling:** Optional sampling for high-volume events (future)

### AI Costs

- **Weekly Generation:** AI insights generated once per week
- **Caching:** Insights cached for 7 days
- **Token Limits:** Max 2000 tokens per generation
- **Fallback:** Graceful degradation if AI service unavailable

## Monitoring & Alerting

### Metrics

- `insightpilots.analytics.events_tracked` - Events by type
- `insightpilots.analytics.cache_hits/misses` - Cache performance
- `insightpilots.analytics.aggregation_duration` - Aggregation timing
- `insightpilots.analytics.errors` - System errors

### Health Checks

- `GET /analytics/health` - Checks database, Redis, cache metrics
- Celery task monitoring via existing infrastructure
- Redis connection pool monitoring

### Logging

- Structured logging with correlation IDs
- Error logging with stack traces
- Performance logging for slow queries

## Troubleshooting

### Events Not Appearing

1. Check browser console for tracking errors
2. Verify consent is enabled in Settings
3. Check `/analytics/health` endpoint
4. Verify database connection
5. Check Redis connectivity

### Dashboard Slow

1. Check cache hit rate in health endpoint
2. Verify aggregation job is running
3. Check database query performance
4. Consider increasing cache TTL

### AI Insights Not Generating

1. Check Celery worker logs
2. Verify Bedrock AI service is available
3. Check token limits and rate limits
4. Review error logs for API failures

## Future Enhancements

- [ ] Real-time dashboard updates via WebSocket
- [ ] Advanced segmentation (by user role, organization, etc.)
- [ ] A/B testing integration
- [ ] Funnel analysis
- [ ] Cohort analysis
- [ ] Predictive analytics
- [ ] Custom event schemas
- [ ] Data export (CSV, JSON)
- [ ] Integration with external BI tools
- [ ] Advanced heatmap visualizations
- [ ] Session replay playback UI
- [ ] Anomaly detection
- [ ] Automated alerting on UX issues

## Security Considerations

- All admin endpoints require authentication and admin role
- Event data sanitized before storage
- Session replay data encrypted at rest
- Sensitive paths normalized to prevent PII leakage
- Rate limiting on public endpoints
- CSRF protection on all endpoints
- SQL injection prevention via ORM
- XSS prevention via input sanitization

## Compliance

- GDPR: Consent management, data retention, right to deletion
- CCPA: Opt-out mechanisms, data transparency
- SOC 2: Audit logging, access controls, encryption
- HIPAA: No PHI collection (not applicable but considered)

## Support

For issues or questions:
1. Check this documentation
2. Review logs in `/var/log/insightpilots/`
3. Contact the platform team
4. Create a GitHub issue with reproduction steps
