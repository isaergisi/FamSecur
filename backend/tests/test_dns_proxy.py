import struct
import unittest

from dns_proxy import nxdomain_response, parse_question, portal_response


def dns_query(name: str) -> bytes:
    labels = b"".join(bytes([len(label)]) + label.encode("ascii") for label in name.split("."))
    return struct.pack("!HHHHHH", 0x1234, 0x0100, 1, 0, 0, 0) + labels + b"\x00" + struct.pack("!HH", 1, 1)


class DnsPacketTests(unittest.TestCase):
    def test_question_is_parsed(self):
        question = parse_question(dns_query("casino.example"))
        self.assertIsNotNone(question)
        self.assertEqual(question[0], "casino.example")
        self.assertEqual(question[1:3], (1, 1))

    def test_block_reply_is_nxdomain(self):
        query = dns_query("casino.example")
        question = parse_question(query)
        response = nxdomain_response(query, question[3])
        _, flags, questions, answers, _, _ = struct.unpack("!HHHHHH", response[:12])
        self.assertEqual(flags & 0xF, 3)
        self.assertEqual(questions, 1)
        self.assertEqual(answers, 0)

    def test_notice_reply_points_a_query_to_portal(self):
        query = dns_query("casino.example")
        question = parse_question(query)
        response = portal_response(query, question, "192.168.1.2")
        self.assertEqual(struct.unpack("!H", response[6:8])[0], 1)
        self.assertEqual(response[-4:], b"\xc0\xa8\x01\x02")
