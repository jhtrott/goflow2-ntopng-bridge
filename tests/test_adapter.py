import io
import json
import unittest
from unittest.mock import patch

from goflow2_ntopng_adapter import HEADER, decode_records, frames_for, map_flow


class AdapterTests(unittest.TestCase):
    def setUp(self):
        self.record = dict(
            src_addr="192.0.2.10", dst_addr="198.51.100.20", proto="UDP",
            src_port=1234, dst_port=4321, bytes=90, packets=1,
            in_if=2, out_if=24, sampler_address="203.0.113.1",
            time_flow_start_ns=1700000000000000000,
            time_flow_end_ns=1700000001000000000, sampling_rate=0,
        )

    def test_flow_mapping_and_wire_header(self):
        flow = map_flow(self.record)
        header, payload = frames_for(flow, 1, 12)
        self.assertEqual(len(header), 24)
        self.assertEqual(HEADER.unpack(header), (b"flow".ljust(16, b"\0"), 2, 1, len(payload), 12))
        self.assertEqual(json.loads(payload), {
            "8": "192.0.2.10", "12": "198.51.100.20", "4": 17,
            "7": 1234, "11": 4321, "1": 90, "2": 1,
            "10": 2, "14": 24, "130": "203.0.113.1",
            "22": 1700000000, "21": 1700000001,
        })

    def test_adjacent_json_and_malformed_tail(self):
        record = json.dumps(self.record)
        values = list(decode_records(io.StringIO(record + record + " junk\n" + record + "\n")))
        self.assertEqual([item for item, err in values if err is None], [self.record] * 3)
        self.assertIsInstance(values[2][1], json.JSONDecodeError)

    def test_igmp_without_system_protocol_database(self):
        with patch("goflow2_ntopng_adapter.socket.getprotobyname", side_effect=OSError) as lookup:
            for protocol in ("IGMP", "igmp", "2", 2):
                self.assertEqual(map_flow(dict(self.record, proto=protocol))["4"], 2)
            lookup.assert_not_called()

    def test_ipv6_and_explicit_sampling(self):
        flow = map_flow(dict(self.record, src_addr="2001:db8::1",
                             dst_addr="2001:db8::2", proto="ICMPv6", sampling_rate=100))
        self.assertEqual((flow["27"], flow["28"], flow["4"], flow["34"]),
                         ("2001:db8::1", "2001:db8::2", 58, 100))


if __name__ == "__main__":
    unittest.main()
