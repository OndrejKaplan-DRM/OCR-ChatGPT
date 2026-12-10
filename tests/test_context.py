import unittest

from ocrstudio.context import check_context


class ContextTests(unittest.TestCase):
    def checked(self, text):
        item = {"text": text, "alternative": text, "reasons": [], "status": "agree"}
        check_context([item])
        self.assertEqual(item["text"], text)
        self.assertEqual(item["alternative"], text)
        return item

    def test_calendar_leap_and_checksum_checks(self):
        for text in ("29. 2. 2024", "IČO: 27074358", "IBAN: CZ65 0800 0000 1920 0014 5399", "DL-2026-041"):
            with self.subTest(text=text):
                self.assertEqual(self.checked(text)["status"], "agree")
        for text in ("29. 2. 2025", "IČO: 27074359", "IBAN: CZ64 0800 0000 1920 0014 5399", "Číslo série I01-008"):
            with self.subTest(text=text):
                line = self.checked(text)
                self.assertEqual(line["status"], "review")
                self.assertTrue(line["context_checks"])

    def test_equal_dash_readings_still_send_the_exact_value_to_review(self):
        for text in ("Změna: —0,05 µmol/l", "–0,05", "-0,05"):
            line = self.checked(text)
            self.assertEqual(line["status"], "review")
            self.assertIn("0,05", line["reasons"][0])
            self.assertIn("znaménko", line["reasons"][0])
        for text in ("−0,05", "AB-1234", "4080-19"):
            self.assertEqual(self.checked(text)["status"], "agree")

    def test_ico_across_separate_regions_marks_value(self):
        label = dict(text="IČO:", box=[15, 20, 75, 43], reasons=[], status="agree")
        value = dict(text="27074359", box=[210, 21, 310, 44], reasons=[], status="agree")
        check_context([value, label])
        self.assertEqual(label["status"], "agree")
        self.assertEqual(value["status"], "review")
