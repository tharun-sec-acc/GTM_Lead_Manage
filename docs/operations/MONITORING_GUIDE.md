# Monitoring guide

Beat schedules app.tasks.measure_backlog every minute on the legacy celery queue. The task reads pending, leased and dead row counts, the maximum overdue seconds, and Redis list depths for named queues. The success timestamp updates after both reads. List depth excludes unacknowledged jobs, ETA tasks and nondefault Redis priority lists.

Enable OpenTelemetry metrics on the sampling worker and verify collector export. Query insightpilots_workflow_delivery_sample and inspect its age. Confirm actual metric names at the collector before relying on alert rules. Scrape, retention and notification delivery require a deployed monitoring check.
