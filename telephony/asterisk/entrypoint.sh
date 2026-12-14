#!/bin/sh
set -e
mkdir -p /etc/asterisk/keys /etc/asterisk/dynamic /var/spool/asterisk/monitor
if [ ! -f /etc/asterisk/keys/asterisk.pem ]; then
  openssl req -x509 -newkey rsa:2048 -keyout /etc/asterisk/keys/asterisk.key \
    -out /etc/asterisk/keys/asterisk.pem -days 3650 -nodes \
    -subj "/CN=asterisk.local" 2>/dev/null
fi
sed -i "s/__ASTERISK_ARI_PASSWORD__/${ASTERISK_ARI_PASSWORD:-insightpilots-dev}/" /etc/asterisk/ari.conf
sed -i "s/__ASTERISK_AMI_PASSWORD__/${ASTERISK_AMI_PASSWORD:-insightpilots-ami-dev}/" /etc/asterisk/manager.conf
sed -i "s/__EXTERNAL_IP__/${EXTERNAL_MEDIA_IP:-127.0.0.1}/" /etc/asterisk/pjsip.conf
# Regenerate extensions_custom.conf on boot if absent (provisioner owns it otherwise)
touch /etc/asterisk/dynamic/pjsip_dynamic.conf
[ -f /etc/asterisk/dynamic/extensions_custom.conf ] || cat > /etc/asterisk/dynamic/extensions_custom.conf <<'DIAL'
[outbound-pstn]
exten => _X.,1,NoOp(No outbound trunk configured)
 same => n,Hangup(34)
[click2call]
exten => outbound,1,NoOp(No outbound trunk configured)
 same => n,Hangup(34)
[inbound-route]
exten => _X.,1,NoOp(No agents provisioned)
 same => n,Hangup(19)
[transfer-dial]
exten => _X.,1,Goto(outbound-pstn,${EXTEN},1)
DIAL
exec asterisk -f -vvv
