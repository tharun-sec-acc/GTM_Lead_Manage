# Real-time delivery

GET /api/events/live accepts an ISO lower bound or a creation timestamp followed by a vertical bar and event ID. The same cursor is returned in the SSE id field and JSON cursor. SQL limits rows by organization and optional event name before paging 200 at a time. The browser retains up to 5,000 recent IDs.

The server sends idle comments and reconnects after five minutes to repeat authorization. An old ISO-only cursor now refers to ingestion time. Created timestamps are not commit sequence numbers. An earlier timestamp that becomes visible after its page was read can require replay from an earlier bound. The stream is a UI aid. Use database-backed deliveries for critical actions.
