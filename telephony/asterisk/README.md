# Asterisk configuration skeleton

Mount point for `docker-compose.telephony.yml` (`./telephony/asterisk` → `/etc/asterisk`).

Minimum files needed for the InsightPilots engine:

| File | Purpose |
|---|---|
| `asterisk.conf` | Core modules (res_pjsip, res_ari, res_http_websocket) |
| `pjsip.conf` | PJSIP endpoints: per-agent WebRTC WSS clients + SIP trunks |
| `http.conf` | ARI on 8088 (internal only), WSS websocket server on 8089 |
| `rtp.conf` | RTP port range — MUST match compose `10000-10100/udp` |
| `ari.conf` | ARI user `insightpilots` — password must equal `ASTERISK_ARI_PASSWORD` |
| `extensions.conf` | Dialplan: `from-internal` context → outbound via trunk |

Security invariants:
- ARI (8088) and AMI (5038) are NOT published — internal docker network only.
- WSS (8089) requires TLS in production; SIP.js connects with short-lived
  credentials issued by `/telephony/token`.
- Dialplan must NOT allow endpoints to dial arbitrary international
  destinations directly — outbound goes through policy-checked ARI originate
  or authenticated trunks with `allowed_prefixes`.
- Set `external_media_address`/`external_signaling_address` to the public
  host for NAT'd deployments (`ASTERISK_PUBLIC_HOST`).
