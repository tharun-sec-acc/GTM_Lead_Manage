# Performance baseline

The current SSE poll reads at most 200 rows with a two-second overlap per connection per second. A burst exceeding 200 rows in the overlap can prevent the cursor advancing. Reproduce with 450 same-timestamp events and a filter excluding the first page. No production p95, throughput, memory or cost measurements are available. Record cardinality, concurrency, warm-up, error rate and query plans before comparing changes.
