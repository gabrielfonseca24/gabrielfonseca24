import datetime as dt
import importlib.util
import tempfile
import unittest
import xml.etree.ElementTree as ET
from pathlib import Path

SPEC = importlib.util.spec_from_file_location(
    "profile", Path(__file__).resolve().parents[1] / "scripts/update_profile.py")
M = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(M)


def fixture():
    weeks = []
    start = dt.date(2025, 12, 28)
    end = dt.date(2026, 12, 24)
    for w in range(52):
        days = []
        for d in range(7):
            date = start + dt.timedelta(days=w*7+d)
            if date > end:
                continue
            days.append({"date": date.isoformat(), "weekday": d,
                         "contributionCount": (w*d) % 6 if (w*3+d*7) % 11 < 4 else 0})
        weeks.append({"contributionDays": days})
    total = sum(day["contributionCount"] for week in weeks for day in week["contributionDays"])
    return {"activity": {"followers": {"totalCount": 2},
            "contributionsCollection": {"totalCommitContributions": 12,
            "contributionCalendar": {"totalContributions": total, "weeks": weeks, "months": []}}},
            "repos": [
                {"name": M.USER, "description": "profile", "stargazerCount": 1,
                 "isFork": False, "isArchived": False, "primaryLanguage": None},
                {"name": "network-inventory", "description": "Local network device inventory & vendor identification.",
                 "stargazerCount": 3, "isFork": False, "isArchived": False, "primaryLanguage": {"name": "Python"}},
                {"name": "fork-demo", "description": "fork", "stargazerCount": 0,
                 "isFork": True, "isArchived": False, "primaryLanguage": None},
            ]}


class ProfileTest(unittest.TestCase):
    def test_stats_and_filter(self):
        metrics, days, projects = M.normalise(fixture())
        self.assertEqual(metrics["Public repositories"], 3)
        self.assertEqual(metrics["Stars on public repos"], 4)
        self.assertEqual(len(days), 362)
        self.assertEqual(metrics["Contributions"], sum(day[2] for day in days))
        self.assertEqual([p["name"] for p in projects], ["network-inventory"])

    def test_svg_and_escaping(self):
        metrics, days, _ = M.normalise(fixture())
        svg = M.calendar_svg(days, snake=True)
        self.assertIn("animateMotion", svg)
        self.assertIn('attributeName="fill"', svg)
        for s in (M.stats_svg(metrics), M.calendar_svg(days), svg,
                  M.stats_svg(None), M.calendar_svg(None),
                  M.project_svg("x<&", 'description & <script>', "Python", 0)):
            ET.fromstring(s)
            self.assertNotIn("<script>", s)

    def test_invalid_calendar(self):
        data = fixture()
        data["activity"]["contributionsCollection"]["contributionCalendar"]["weeks"][0]["contributionDays"][0]["weekday"] = 8
        with self.assertRaises(ValueError):
            M.normalise(data)

    def test_block_and_files(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "assets/projects").mkdir(parents=True)
            (root / "assets/projects/card-4.svg").write_text("stale")
            readme = root / "README.md"
            readme.write_text("Private edits preserved.\n" + M.START + "\nold\n" + M.END + "\nTail")
            M.write_visuals(root, fixture())
            self.assertIn("Private edits preserved.", readme.read_text())
            self.assertIn("network-inventory", readme.read_text())
            self.assertIn("Tail", readme.read_text())
            self.assertFalse((root / "assets/projects/card-4.svg").exists())
            self.assertTrue((root / "assets/generated/snake.svg").exists())
            self.assertTrue((root / "assets/projects/card-1.svg").exists())

    def test_project_layout(self):
        original = M.START + M.END
        projects = [{"name": "one"}, {"name": "two"}]
        single = M.replace_project_block(original, projects[:1])
        self.assertIn('width="580"', single)
        pair = M.replace_project_block(single, projects)
        self.assertEqual(pair.count('width="48%"'), 2)
        self.assertEqual(single, M.replace_project_block(pair, projects[:1]))

    def test_marker_validation(self):
        with self.assertRaises(ValueError):
            M.replace_project_block("No markers", [])
        with self.assertRaises(ValueError):
            M.replace_project_block(M.START + M.END, [{"name": "../../wrong"}])


if __name__ == "__main__":
    unittest.main()
