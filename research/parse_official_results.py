"""Parse saved BOAT RACE result HTML; no network or production dependencies."""

import argparse
from collections import Counter
from datetime import date
from html.parser import HTMLParser
import json
from pathlib import Path
import re
import unicodedata

KIMARITE = {"逃げ", "差し", "まくり", "まくり差し", "抜き", "恵まれ"}
CANCELLED = {"レース中止", "開催中止"}
RESULT_HEADER = ("着", "枠", "ボートレーサー", "レースタイム")
BOATS = set(range(1, 7))


def normalize(text):
    return " ".join(unicodedata.normalize("NFKC", text).split())


class ResultMarkup(HTMLParser):
    def __init__(self, source):
        super().__init__()
        self.tables = []
        self.stack = []
        self.cancelled = False
        self.heading = None
        self.feed(source)
        self.close()

    def handle_starttag(self, tag, attrs):
        classes = dict(attrs).get("class", "").split()
        if tag == "h3" and "title12_title" in classes:
            self.heading = []
        if tag == "table":
            self.stack.append({"rows": [], "row": None, "cell": None})
        if not self.stack:
            return
        table = self.stack[-1]
        if tag == "tr":
            table["row"] = []
        elif tag in {"td", "th"} and table["row"] is not None:
            table["cell"] = {
                "tag": tag, "text": [], "marks": [], "start_number": False
            }
        elif (tag == "span" and table["cell"] is not None
              and "table1_boatImage1Number" in classes):
            table["cell"]["start_number"] = True
            table["cell"]["marks"].append("")

    def handle_data(self, data):
        if self.heading is not None:
            self.heading.append(data)
        if self.stack and (cell := self.stack[-1]["cell"]) is not None:
            cell["text"].append(data)
            if cell["start_number"]:
                cell["marks"][-1] += data

    def handle_endtag(self, tag):
        if tag == "h3" and self.heading is not None:
            self.cancelled |= normalize("".join(self.heading)) in CANCELLED
            self.heading = None
        if not self.stack:
            return
        table = self.stack[-1]
        if tag == "span" and table["cell"] is not None:
            table["cell"]["start_number"] = False
        elif tag in {"td", "th"} and table["cell"] is not None:
            cell = table["cell"]
            cell["text"] = normalize("".join(cell["text"]))
            table["row"].append(cell)
            table["cell"] = None
        elif tag == "tr" and table["row"] is not None:
            table["rows"].append(table["row"])
            table["row"] = None
        elif tag == "table":
            self.tables.append(self.stack.pop()["rows"])

    def matching(self, pattern):
        return [
            [row for row in rows if row and all(c["tag"] == "td" for c in row)]
            for rows in self.tables
            if any(
                tuple(c["text"] for c in row if c["tag"] == "th") == pattern
                for row in rows
            )
        ]


def parse_race(source, *, allow_tied_first=False):
    page = ResultMarkup(source)
    results = page.matching(RESULT_HEADER)
    starts = page.matching(("スタート情報",))
    methods = page.matching(("決まり手",))
    pending = {"status": "unresolved", "kimarite": None, "boats": []}

    def unresolved(reason):
        return {**pending, "reason": reason}

    if page.cancelled:
        if results or starts or methods:
            return unresolved("conflicting_cancellation_marker")
        return {**pending, "status": "cancelled"}
    if any(len(tables) != 1 for tables in (results, starts, methods)):
        return unresolved("missing_or_ambiguous_result_tables")

    finish = {}
    for row in results[0]:
        if len(row) != 4 or not re.fullmatch(r"[1-6]", row[1]["text"]):
            return unresolved("invalid_finish_row")
        match = re.match(r"^([0-9]{4})(?:\s|$)", row[2]["text"])
        boat = int(row[1]["text"])
        if not match or boat in finish:
            return unresolved("missing_registration_or_duplicate_boat")
        finish[boat] = (row[0]["text"], int(match[1]))
    if set(finish) != BOATS or len({racer for _, racer in finish.values()}) != len(BOATS):
        return unresolved("incomplete_or_duplicate_registration")

    order = []
    for row in starts[0]:
        marks = [normalize(m) for c in row for m in c["marks"]]
        if len(marks) != 1 or not re.fullmatch(r"[1-6]", marks[0]):
            return unresolved("invalid_start_row")
        order.append(int(marks[0]))
    # The start diagram is in course order. Its labels are boat numbers, not courses.
    expected = {boat for boat, (rank, _) in finish.items() if rank != "欠"}
    if not order or len(order) != len(set(order)) or set(order) != expected:
        return unresolved("start_finish_mismatch")
    courses = {boat: course for course, boat in enumerate(order, start=1)}

    values = [cell["text"] for row in methods[0] for cell in row]
    if len(values) != 1 or values[0] not in KIMARITE:
        return unresolved("unknown_kimarite")
    winners = [boat for boat, (rank, _) in finish.items() if rank == "1"]
    if not winners or (len(winners) > 1 and not allow_tied_first) or not set(winners) <= courses.keys():
        return unresolved("missing_or_ambiguous_winner")
    return {
        "status": "result", "kimarite": values[0], "winner_boat": winners[0] if len(winners) == 1 else None,
        "boats": [
            {"boat": boat, "registration": racer, "course": courses.get(boat),
             "finish": rank}
            for boat, (rank, racer) in sorted(finish.items())
        ],
    }


def parse_snapshot(directory):
    manifest = json.loads((directory / "manifest.json").read_text(encoding="utf-8"))
    day = date.fromisoformat(manifest["date"]).isoformat()
    keys = set()
    for row in manifest["rows"]:
        venue, race = row["venue"], row["race"]
        if type(venue) is not int or type(race) is not int or not (
            1 <= venue <= 24 and 1 <= race <= 12
        ):
            raise ValueError(f"Invalid venue/race in manifest: {venue!r}/{race!r}")
        if (venue, race) in keys:
            raise ValueError(f"Duplicate race in manifest: {venue:02d}-{race:02d}")
        keys.add((venue, race))
    if not keys or manifest.get("unique", len(keys)) != len(keys):
        raise ValueError("Inconsistent race count in manifest")

    races = []
    for venue, race in sorted(keys):
        html_path = directory / f"{venue:02d}-{race:02d}.html"
        try:
            result = parse_race(html_path.read_text(encoding="utf-8"))
        except (OSError, UnicodeError):
            result = {
                "status": "unresolved", "reason": "missing_or_unreadable_html",
                "kimarite": None, "boats": [],
            }
        races.append({"venue": venue, "race": race, **result})

    counts = Counter(row["status"] for row in races)
    return {
        "date": day,
        "total": len(races),
        "counts": {key: counts[key] for key in ("result", "cancelled", "unresolved")},
        "races": races,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("snapshot", type=Path, help="Directory with manifest.json and saved HTML")
    parser.add_argument("--output", required=True, type=Path)
    args = parser.parse_args()
    report = parse_snapshot(args.snapshot)
    with args.output.open("x", encoding="utf-8") as output:
        json.dump(report, output, ensure_ascii=False, indent=2)
        output.write("\n")
    print(json.dumps({"total": report["total"], **report["counts"]}))
    return int(bool(report["counts"]["unresolved"]))


if __name__ == "__main__":
    raise SystemExit(main())
