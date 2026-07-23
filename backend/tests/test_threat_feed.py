import unittest

from threat_feed import _hostname_from_address, matches_domain


class ThreatFeedTests(unittest.TestCase):
    def test_url_host_is_extracted_for_dns_matching(self):
        self.assertEqual(_hostname_from_address("https://example.test/login"), "example.test")

    def test_domain_is_preserved(self):
        self.assertEqual(_hostname_from_address("malicious.example"), "malicious.example")

    def test_parent_domain_matches_but_lookalike_does_not(self):
        domains = frozenset({"bad.example"})
        self.assertTrue(matches_domain("login.bad.example", domains))
        self.assertFalse(matches_domain("notbad.example", domains))
