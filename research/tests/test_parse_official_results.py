import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from research.parse_official_results import parse_race, parse_snapshot


def table(headers, rows):
    header = "".join(f"<th>{h}</th>" for h in headers)
    body = "".join(
        "<tbody><tr>" + "".join(f"<td>{cell}</td>" for cell in row) + "</tr></tbody>"
        for row in rows
    )
    return f"<table><thead><tr>{header}</tr></thead>{body}</table>"


def race_html(order=(1, 2, 3, 5, 6, 4), withdrawn=(), method="まくり差し"):
    rows = []
    for rank, boat in enumerate((6, 1, 2, 4, 3, 5), 1):
        official_rank = "欠" if boat in withdrawn else "１２３４５６"[rank - 1]
        rows.append([official_rank, str(boat),
                     f'<span class="is-fs12">{4100 + boat}</span>&nbsp;<span>選手</span>',
                     ""])
    return (
        table(("着", "枠", "ボートレーサー", "レースタイム"), rows)
        + table(("スタート情報",), [
            [f'<span class="table1_boatImage1Number is-type{b}">{b}</span><span>.17</span>']
            for b in order
        ])
        + table(("決まり手",), [[method]])
    )


CANCELLED_HTML = '<div class="title12"><h3 class="title12_title is-type1">レース中止</h3></div>'


class ParseRaceTests(unittest.TestCase):
    def test_course_is_start_diagram_order_not_boat_or_finish_order(self):
        result = parse_race(race_html())
        self.assertEqual(result["status"], "result")
        self.assertEqual(result["winner_boat"], 6)
        self.assertEqual(result["kimarite"], "まくり差し")
        self.assertEqual([b["course"] for b in result["boats"]], [1, 2, 3, 6, 4, 5])
        self.assertEqual(result["boats"][5],
                         {"boat": 6, "registration": 4106, "course": 5, "finish": "1"})

    def test_withdrawn_boat_retains_registration_but_not_course(self):
        result = parse_race(race_html(order=(2, 5, 3, 4, 6), withdrawn=(1,)))
        self.assertEqual(result["status"], "result")
        self.assertEqual(result["boats"][0],
                         {"boat": 1, "registration": 4101, "course": None, "finish": "欠"})
        self.assertEqual([b["course"] for b in result["boats"]], [None, 1, 3, 4, 2, 5])

    def test_explicit_cancellation_without_results_is_cancelled(self):
        self.assertEqual(parse_race(CANCELLED_HTML)["status"], "cancelled")

    def test_plain_cancellation_text_is_not_a_status_marker(self):
        self.assertEqual(parse_race("<p>お知らせ：レース中止</p>")["status"], "unresolved")
        self.assertEqual(parse_race("<h3>レース中止</h3>")["status"], "unresolved")
        self.assertEqual(parse_race(race_html() + "<p>レース中止</p>")["status"], "result")

    def test_result_and_cancellation_conflict(self):
        result = parse_race(race_html() + CANCELLED_HTML)
        self.assertEqual(result["reason"], "conflicting_cancellation_marker")

    def test_missing_or_duplicate_start_does_not_guess_course(self):
        for order in [(1, 2, 3, 4, 5), (1, 2, 3, 4, 5, 5), ()]:
            with self.subTest(order=order):
                result = parse_race(race_html(order=order))
                self.assertEqual(result["reason"], "start_finish_mismatch")
                self.assertEqual(result["boats"], [])

    def test_missing_or_duplicate_registration_does_not_guess(self):
        source = race_html()
        for replacement in ("----", "4102"):
            with self.subTest(replacement=replacement):
                self.assertEqual(parse_race(source.replace("4101", replacement))["status"],
                                 "unresolved")

    def test_unknown_kimarite_is_unresolved(self):
        self.assertEqual(parse_race(race_html(method="-"))["reason"], "unknown_kimarite")


class SnapshotTests(unittest.TestCase):
    def test_cli_reports_all_outcomes_without_changing_input_or_overwriting_output(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            manifest = {"date": "2026-12-02", "unique": 3, "rows": [
                {"venue": 11, "race": 2}, {"venue": 11, "race": 1}, {"venue": 1, "race": 1}
            ]}
            (root / "manifest.json").write_text(json.dumps(manifest), encoding="utf-8")
            (root / "01-01.html").write_text(race_html(), encoding="utf-8")
            (root / "11-01.html").write_text(CANCELLED_HTML, encoding="utf-8")
            originals = {p.name: p.read_bytes() for p in root.iterdir()}
            out = root / "output.json"
            script = Path(__file__).resolve().parents[1] / "parse_official_results.py"
            cmd = [sys.executable, str(script), str(root), "--output", str(out)]
            run = subprocess.run(cmd, capture_output=True, text=True)
            self.assertEqual(run.returncode, 1, run.stderr)
            doc = json.loads(out.read_text(encoding="utf-8"))
            self.assertEqual(doc["counts"], {"result": 1, "cancelled": 1, "unresolved": 1})
            self.assertEqual(doc["races"][2]["reason"], "missing_or_unreadable_html")
            original_output = out.read_bytes()
            (root / "11-02.html").write_text(CANCELLED_HTML, encoding="utf-8")
            self.assertEqual(subprocess.run(cmd, capture_output=True).returncode, 1)
            self.assertEqual(out.read_bytes(), original_output)
            out.unlink()
            self.assertEqual(subprocess.run(cmd, capture_output=True).returncode, 0)
            self.assertEqual({k: (root / k).read_bytes() for k in originals}, originals)

    def test_duplicate_manifest_key_fails_instead_of_counting_twice(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "manifest.json").write_text(json.dumps({
                "date": "2026-12-02", "rows": [{"venue": 1, "race": 1}] * 2
            }), encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "Duplicate race"):
                parse_snapshot(root)


if __name__ == "__main__":
    unittest.main()
