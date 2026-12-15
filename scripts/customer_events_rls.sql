-- Run as the migration owner after upgrading all API and worker processes.
BEGIN;
SET LOCAL lock_timeout = '5s';
ALTER TABLE public.customer_events ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.customer_events FORCE ROW LEVEL SECURITY;
DROP POLICY IF EXISTS customer_event_tenant ON public.customer_events;
CREATE POLICY customer_event_tenant ON public.customer_events
    USING (organization_id = NULLIF(current_setting('insightpilots.organization_id', true), ''))
    WITH CHECK (organization_id = NULLIF(current_setting('insightpilots.organization_id', true), ''));
COMMIT;
