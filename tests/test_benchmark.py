import unittest

from ocrstudio.benchmark import distance, evaluate, summarize


def observation(text, column, status="agree"):
    return {"text": text, "box": [column * 100, 10, column * 100 + 80, 40], "status": status}


def evaluate_lines(expected, observed):
    case = {"id": "test", "lines": expected}
    page = {"lines": observed, "warnings": [], "engines": [], "rotation": 0}
    return evaluate(case, page)


class BenchmarkTests(unittest.TestCase):
    def test_distance_counts_edits_and_canonical_equivalence(self):
        self.assertEqual(distance("e\u030c", "ě"), 0)
        self.assertEqual(distance("Jedna", "ednu"), 2)
        self.assertEqual(distance("IO0", "loO"), 3)
        self.assertEqual(distance("", "kůň"), 3)

    def test_missed_field_and_unmatched_agreement(self):
        reference = [dict(observation("0080", 0), field="vs"), observation("Kč", 1)]
        actual = [observation("Kč", 1), observation("X", 2)]
        result = evaluate_lines(reference, actual)
        summary = summarize([result])
        counts = result["counts"]
        self.assertEqual((counts["exact_fields"], counts["reference_fields"]), (0, 1))
        self.assertEqual(counts["agreed_edits"], 1)
        self.assertEqual(counts["extra_agreed_lines"], 1)
        self.assertEqual(summary["aligned_agreed_character_error_rate"], 1 / 2)
        self.assertEqual(summary["aligned_agreed_character_coverage"], 2 / 6)

    def test_geometry_prevents_accidental_exact_field_and_detects_reading_order(self):
        a, b = observation("1108", 0), observation("1180", 1)
        swapped = evaluate_lines([a, b], [observation("1180", 0), observation("1108", 1)])
        self.assertEqual(swapped["counts"]["incorrect_agreed_regions"], 2)
        reordered = evaluate_lines([a, b], [b, a])
        self.assertEqual(reordered["counts"]["exact_lines"], 2)
        self.assertGreater(reordered["counts"]["document_edits"], 0)

    def test_field_extraction_from_a_merged_line_depends_on_pixel_position(self):
        label, value = observation("Kód", 0), dict(observation("0080", 1), field="vs")
        merged = {"text": "Kód 0080", "box": [0, 10, 180, 40], "status": "agree",
                  "words": [label, value]}
        counts = evaluate_lines([label, value], [merged])["counts"]
        self.assertEqual(counts["exact_fields"], 1)
        self.assertEqual(counts["exact_lines"], 0)
        self.assertEqual(counts["agreed_edits"], 0)

    def test_zero_denominators_and_micro_average(self):
        blank = evaluate_lines([], [observation("A", 0)])
        single = evaluate_lines([observation("AB", 0)], [observation("AB", 0, "single")])
        self.assertIsNone(summarize([blank])["character_error_rate"])
        result = summarize([blank, single])
        self.assertEqual(result["character_error_rate"], 1 / 2)
        self.assertIsNone(result["aligned_agreed_character_error_rate"])
        self.assertEqual(result["aligned_agreed_character_coverage"], 0)

    def test_cell_must_exist_even_if_expected_empty(self):
        grid = {"box": [0, 0, 400, 200]}
        result = evaluate({"id": "table", "lines": [], "tables": [dict(grid, rows=[["A", ""]])]},
                          {"lines": [], "engines": [], "warnings": [], "rotation": 0,
                           "tables": [dict(grid, rows=[["A"]])]})
        self.assertEqual(result["counts"]["correct_table_shapes"], 0)
        self.assertEqual(result["counts"]["exact_cells"], 1)
        self.assertEqual(result["counts"]["reference_cells"], 2)
