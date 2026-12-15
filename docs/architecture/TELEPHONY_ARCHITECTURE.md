# Telephony

Asterisk and Coturn use a separate Compose configuration. Recording processing routes to the media queue. A shared worker can still consume media by default. Dedicate a media pool before treating compute as isolated.

The fact extraction producer now calls record_event with an EventIngest payload and call-scoped key. Existing fact writes and briefing generation may commit separately. No live calls, provider recordings or SIP throughput tests were performed in this run.
