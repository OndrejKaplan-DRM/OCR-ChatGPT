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
