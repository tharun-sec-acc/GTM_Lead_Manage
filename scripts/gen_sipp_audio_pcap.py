#!/usr/bin/env python3
"""Generate a small PCMU silence RTP pcap for SIPp play_pcap_audio.

Writes Ethernet/IPv4/UDP/RTP packets (20 ms frames, 50 packets/second).
Usage: python3 scripts/gen_sipp_audio_pcap.py sipp/audio.pcap [seconds]
"""
import socket
import struct
import sys
from pathlib import Path


def checksum(data: bytes) -> int:
    if len(data) % 2:
        data += b"\x00"
    total = sum(struct.unpack(f"!{len(data) // 2}H", data))
    while total >> 16:
        total = (total & 0xFFFF) + (total >> 16)
    return ~total & 0xFFFF


def build_packet(seq: int, timestamp: int) -> bytes:
    payload = b"\xff" * 160  # G.711 mu-law silence
    rtp = struct.pack("!BBHII", 0x80, 0, seq & 0xFFFF, timestamp & 0xFFFFFFFF, 0x12345678) + payload
    udp_len = 8 + len(rtp)
    udp = struct.pack("!HHHH", 40000, 40002, udp_len, 0) + rtp
    src_ip = socket.inet_aton("10.99.0.1")
    dst_ip = socket.inet_aton("10.99.0.2")
    total_len = 20 + len(udp)
    ip_header = struct.pack("!BBHHHBBH4s4s", 0x45, 0, total_len, 0, 0x4000, 64, 17, 0, src_ip, dst_ip)
    ip_header = ip_header[:10] + struct.pack("!H", checksum(ip_header)) + ip_header[12:]
    eth = b"\x02\x00\x00\x00\x00\x01" + b"\x02\x00\x00\x00\x00\x02" + b"\x08\x00"
    return eth + ip_header + udp


def main() -> int:
    out = Path(sys.argv[1] if len(sys.argv) > 1 else "sipp/audio.pcap")
    seconds = float(sys.argv[2]) if len(sys.argv) > 2 else 2.0
    frames = int(seconds * 50)
    out.parent.mkdir(parents=True, exist_ok=True)
    with out.open("wb") as handle:
        handle.write(struct.pack("<IHHIIII", 0xA1B2C3D4, 2, 4, 0, 0, 65535, 1))
        for i in range(frames):
            packet = build_packet(i + 1, i * 160)
            ts_sec = i // 50
            ts_usec = (i % 50) * 20000
            handle.write(struct.pack("<IIII", ts_sec, ts_usec, len(packet), len(packet)))
            handle.write(packet)
    print(f"Wrote {out} ({frames} RTP packets, {seconds}s)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
