import unittest
from unittest.mock import patch

from classifier import analyze_domain
from storage import initialize

ALL_CATEGORIES = ["gambling", "adult", "drugs", "phishing", "malware"]


class ClassifierTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        initialize()

    def test_exact_gambling_label_is_blocked(self):
        decision = analyze_domain("casino.example", ALL_CATEGORIES, 70)
        self.assertEqual(decision.action, "block")
        self.assertEqual(decision.category, "gambling")
        self.assertGreaterEqual(decision.score, 70)

    def test_official_gambling_feed_domain_is_blocked(self):
        decision = analyze_domain("0x.bet", ALL_CATEGORIES, 70)
        self.assertEqual(decision.action, "block")
        self.assertEqual(decision.category, "gambling")
        self.assertEqual(decision.score, 100)
        self.assertIn("official gambling domain feed", decision.reasons[0])

    def test_official_gambling_feed_matches_subdomains(self):
        decision = analyze_domain("login.0x.bet", ALL_CATEGORIES, 70)
        self.assertEqual(decision.action, "block")
        self.assertEqual(decision.score, 100)

    @patch("classifier.matches_usom_feed")
    def test_usom_phishing_match_is_blocked(self, matches_usom_feed):
        matches_usom_feed.side_effect = lambda _domain, category: category == "phishing"
        decision = analyze_domain("fake-bank.example", ALL_CATEGORIES, 70)
        self.assertEqual(decision.action, "block")
        self.assertEqual(decision.category, "phishing")
        self.assertEqual(decision.score, 100)

    @patch("classifier.matches_usom_feed", return_value=True)
    def test_usom_feed_respects_disabled_category(self, _matches_usom_feed):
        decision = analyze_domain("fake-bank.example", ["gambling"], 70)
        self.assertEqual(decision.action, "allow")

    @patch("classifier.matches_adult_feed", return_value=True)
    def test_curated_adult_feed_match_is_blocked(self, _matches_adult_feed):
        decision = analyze_domain("adult-test.example", ALL_CATEGORIES, 70)
        self.assertEqual(decision.action, "block")
        self.assertEqual(decision.category, "adult")
        self.assertEqual(decision.score, 100)

    @patch("classifier.matches_adult_feed", return_value=True)
    def test_adult_feed_respects_disabled_category(self, _matches_adult_feed):
        decision = analyze_domain("adult-test.example", ["gambling"], 70)
        self.assertEqual(decision.action, "allow")

    def test_requested_turkish_adult_fragments_are_blocked(self):
        for fragment in ("sikis", "sikmek", "7dk", "doeda", "badtv"):
            with self.subTest(fragment=fragment):
                decision = analyze_domain(f"{fragment}-portal.example", ALL_CATEGORIES, 70)
                self.assertEqual(decision.action, "block")
                self.assertEqual(decision.category, "adult")
                self.assertGreaterEqual(decision.score, 70)

    def test_ambiguous_numeric_fragment_is_not_blocked_alone(self):
        for domain in ("product31.example", "31.example", "sex.example", "teen.example"):
            with self.subTest(domain=domain):
                decision = analyze_domain(domain, ALL_CATEGORIES, 70)
                self.assertEqual(decision.action, "allow")
                self.assertEqual(decision.score, 35)

    def test_two_ambiguous_adult_signals_reach_threshold(self):
        decision = analyze_domain("teen-sex.example", ALL_CATEGORIES, 70)
        self.assertEqual(decision.action, "block")
        self.assertEqual(decision.category, "adult")

    def test_inactive_category_is_not_blocked(self):
        decision = analyze_domain("casino.example", ["adult"], 70)
        self.assertEqual(decision.action, "allow")

    def test_gambling_substring_is_blocked_in_high_recall_mode(self):
        decision = analyze_domain("better.example", ALL_CATEGORIES, 70)
        self.assertEqual(decision.action, "block")
        self.assertGreaterEqual(decision.score, 70)

    def test_keyword_with_numeric_variant_is_blocked(self):
        decision = analyze_domain("bet2x.com", ALL_CATEGORIES, 70)
        self.assertEqual(decision.action, "block")
        self.assertEqual(decision.category, "gambling")
        self.assertGreaterEqual(decision.score, 70)
        self.assertIn("kumar anahtar kelimesi", decision.reasons[0])

    def test_repeated_gambling_keyword_is_blocked(self):
        decision = analyze_domain("betebet.com", ALL_CATEGORIES, 70)
        self.assertEqual(decision.action, "block")
        self.assertEqual(decision.category, "gambling")
        self.assertGreaterEqual(decision.score, 70)
        self.assertIn("kumar anahtar kelimesi", decision.reasons[0])

    def test_kasino_keyword_is_blocked(self):
        decision = analyze_domain("kasino.example", ALL_CATEGORIES, 70)
        self.assertEqual(decision.action, "block")
        self.assertEqual(decision.category, "gambling")
        self.assertGreaterEqual(decision.score, 70)

    def test_win_and_bet_combination_is_blocked(self):
        decision = analyze_domain("winbet.example", ALL_CATEGORIES, 70)
        self.assertEqual(decision.action, "block")
        self.assertEqual(decision.category, "gambling")
        self.assertGreaterEqual(decision.score, 70)

    def test_win_substring_is_blocked_in_high_recall_mode(self):
        decision = analyze_domain("winner.example", ALL_CATEGORIES, 70)
        self.assertEqual(decision.action, "block")
        self.assertGreaterEqual(decision.score, 70)

    def test_known_betting_brand_fragment_is_blocked(self):
        decision = analyze_domain("matbet.com", ALL_CATEGORIES, 70)
        self.assertEqual(decision.action, "block")
        self.assertEqual(decision.category, "gambling")
        self.assertGreaterEqual(decision.score, 70)

    def test_url_input_is_normalized(self):
        decision = analyze_domain("https://xxx.example/anything", ALL_CATEGORIES, 70)
        self.assertEqual(decision.domain, "xxx.example")
        self.assertEqual(decision.category, "adult")
