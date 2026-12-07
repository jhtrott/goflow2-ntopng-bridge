#!/usr/bin/env python3
"""Publish GoFlow2 newline-delimited JSON to ntopng Professional over ZeroMQ.

Requires pyzmq. Accepts one or more JSON values per input line.
This prototype sends flow records only, with no nProbe dependency.
GoFlow2 should run with its JSON formatter and stdout transport.
"""
import argparse
import ipaddress
import json
import socket
import struct
import sys

HEADER = struct.Struct("!16sBBHI")
PROTOCOLS = {"ICMP": 1, "IGMP": 2, "TCP": 6, "UDP": 17, "IPV6-ICMP": 58, "ICMPV6": 58}
OPTIONAL_NUMERIC = {
    "in_if": "10", "out_if": "14", "src_as": "16", "dst_as": "17",
    "tcp_flags": "6", "ip_tos": "5", "src_vlan": "58",
}


def protocol(value):
    if isinstance(value, str) and not value.isdecimal():
        for name in (value, value.upper()):
            if name in PROTOCOLS:
                return PROTOCOLS[name]
        try:
            return socket.getprotobyname(value.lower())
        except OSError as exc:
            raise ValueError(f"unknown IP protocol: {value!r}") from exc
    number = int(value)
    if not 0 <= number <= 255:
        raise ValueError("IP protocol outside 0–255")
    return number


def map_flow(record):
    src, dst = (ipaddress.ip_address(record[key]) for key in ("src_addr", "dst_addr"))
    if src.version != dst.version:
        raise ValueError("mixed IP address families")
    src_key, dst_key = ("8", "12") if src.version == 4 else ("27", "28")
    flow = {
        src_key: str(src), dst_key: str(dst),
        "4": protocol(record["proto"]),
        "7": int(record.get("src_port", 0)),
        "11": int(record.get("dst_port", 0)),
        "1": int(record["bytes"]), "2": int(record["packets"]),
    }
    end = int(record.get("time_flow_end_ns", 0) or record["time_received_ns"])
    start = int(record.get("time_flow_start_ns", 0) or end)
    flow.update({"22": start // 1_000_000_000, "21": end // 1_000_000_000})
    for name, field in OPTIONAL_NUMERIC.items():
        if record.get(name):
            flow[field] = int(record[name])

    if record.get("sampler_address"):
        exporter = ipaddress.ip_address(record["sampler_address"])
        if not exporter.is_unspecified:
            flow["130" if exporter.version == 4 else "131"] = str(exporter)
    if int(record.get("sampling_rate", 0)) > 1:
        flow["34"] = int(record["sampling_rate"])
    return flow


def frames_for(flow, source_id, message_id):
    payload = json.dumps(flow, separators=(",", ":")).encode("utf-8")
    return [HEADER.pack(b"flow", 2, source_id, len(payload), message_id), payload]


def decode_records(stream):
    """Yield decoded values, or an error for a malformed remainder."""
    decoder = json.JSONDecoder()
    for line in stream:
        rest = line.lstrip()
        while rest:
            try:
                record, end = decoder.raw_decode(rest)
            except json.JSONDecodeError as exc:
                yield None, exc
                break
            yield record, None
            rest = rest[end:].lstrip()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--bind", required=True, help="ZMQ TCP endpoint to publish on")
    parser.add_argument("--source-id", type=int, default=1, help="ZMQ transport ID, 1–255")
    args = parser.parse_args()
    if not 1 <= args.source_id <= 255:
        parser.error("--source-id must be between 1 and 255")
    try:
        import zmq
    except ImportError:
        parser.exit(1, "Missing pyzmq. Use the Python that ran the earlier ZMQ capture.\n")

    sent = skipped = 0
    with zmq.Context() as ctx, ctx.socket(zmq.PUB) as pub:
        pub.setsockopt(zmq.LINGER, 0)
        pub.bind(args.bind)
        print(f"Publishing flows on {args.bind}", file=sys.stderr, flush=True)
        try:
            for record, decode_error in decode_records(sys.stdin):
                try:
                    if decode_error is not None:
                        raise decode_error
                    if not isinstance(record, dict):
                        raise ValueError("expected a JSON object")
                    flow = map_flow(record)
                    frames = frames_for(flow, args.source_id, (sent + 1) & 0xFFFFFFFF)
                except (ValueError, TypeError, KeyError, OverflowError) as exc:
                    skipped += 1
                    if skipped <= 5:
                        print(f"Skipped input: {exc}", file=sys.stderr, flush=True)
                    continue
                pub.send_multipart(frames)
                sent += 1
                if sent == 1 or sent % 1000 == 0:
                    print(f"Published {sent} flow(s), skipped {skipped}", file=sys.stderr, flush=True)
        except KeyboardInterrupt:
            pass
        finally:
            print(f"Stopped: published {sent}, skipped {skipped}", file=sys.stderr, flush=True)


if __name__ == "__main__":
    main()
