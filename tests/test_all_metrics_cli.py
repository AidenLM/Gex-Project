"""Run the public CLI and check every currently implemented metric."""

import csv
import json
import os
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest


PROJECT = Path(__file__).resolve().parents[1]
EXPECTED = {
    "AB": 1, "NAB": 1, "CII": 1, "CNII": 1, "CE": 1, "CNE": 1, "IEI": 1, "INEI": 1,
    "AddLGM": 4, "DelLGM": 1, "ChurnGM": 3, "NoMGM": 1,
    "AddLOC": 6, "DelLOC": 3, "churnLOC": 3, "AddF": 1, "DelF": 1,
    "AddSAM": 4, "DelSAM": 1, "ChurnSAM": 3,
    "NoC": 2, "DiP": 4.0, "ICT": 2.0,
}
CSV_ALIASES = {
    "AB": "NoAB", "NAB": "NoNAB", "CII": "NoCII", "CNII": "NoCnII",
    "CE": "NoCE", "CNE": "NonCE", "IEI": "NoIEI", "INEI": "NoInEI",
}


class AllMetricsCliTest(unittest.TestCase):
    def test_exact_totals_for_all_23_metrics(self):
        with TemporaryDirectory() as tmp:
            repo = Path(tmp)

            def git(*args, env=None):
                return subprocess.run(
                    ["git", "-C", str(repo), *args],
                    check=True, capture_output=True, text=True, env=env,
                ).stdout.strip()

            def write(path, source):
                target = repo / path
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_text(source, encoding="utf-8", newline="\n")

            def commit(subject, *, other=False, day=1):
                git("add", "-A")
                args = ["commit", "-qm", subject]
                if other:
                    args.append("--author=Other Developer <other@example.test>")
                date = f"2025-01-{day:02d}T12:00:00+00:00"
                git(*args, env={**os.environ, "GIT_AUTHOR_DATE": date, "GIT_COMMITTER_DATE": date})
                return git("rev-parse", "HEAD")

            git("init", "-q", "-b", "main")
            git("config", "user.name", "Target Developer")
            git("config", "user.email", "target@example.test")
            git("config", "core.autocrlf", "false")

            write("pom.xml", "<project>\n  <name>old</name>\n</project>\n")
            write("Obsolete.java", "class Obsolete {\n}\n")
            existing = "import org.springframework.stereotype.Service;\n@Service\nclass Existing {}\n"
            write("Existing.java", existing)
            commit("Starting code by another developer", other=True)

            write(
                "Types.java",
                "import org.springframework.stereotype.Service;\n"
                "interface Exportable {}\n"
                "interface Detailed extends Exportable {}\n"
                "class Base {}\n"
                "@Service\n"
                "abstract class Report extends Base implements Detailed {}\n",
            )
            write(
                "beans.xml",
                '<beans xmlns="http://www.springframework.org/schema/beans">\n'
                '  <bean id="report" class="Report"/>\n</beans>\n',
            )
            first = commit("Add Java types and Spring configuration", day=2)

            write("pom.xml", "<project>\n  <name>new</name>\n  <version>1</version>\n</project>\n")
            write("child/build.gradle", "plugins { id 'java' }\nversion = '1'\n")
            (repo / "Obsolete.java").unlink()
            write("Existing.java", existing.replace("@Service\n", ""))
            second = commit("Edit Maven build, add Gradle module, and remove Java code", day=6)

            write("Unrelated.java", "@org.springframework.stereotype.Service class Unrelated {}\n")
            write("unrelated/pom.xml", "<project/>\n")
            commit("Changes that must not be counted", other=True, day=9)

            cli = [sys.executable, str(PROJECT / "run_metrics.py"), str(repo), first, second]
            metrics = json.loads(subprocess.check_output(cli, cwd=PROJECT, text=True))
            self.assertEqual(metrics, EXPECTED)
            by_csv_name = json.loads(
                subprocess.check_output([*cli, "--dataset-names"], cwd=PROJECT, text=True)
            )
            self.assertEqual(by_csv_name, {CSV_ALIASES.get(k, k): v for k, v in EXPECTED.items()})
            dataset = PROJECT / "feature_extraction" / "data" / "dataset_dev_anonymized.csv"
            with dataset.open(encoding="utf-8", newline="") as source:
                self.assertTrue(set(by_csv_name) <= set(next(csv.reader(source))))

            git("checkout", "-qb", "side", first)
            write("side.md", "A separate branch\n")
            commit("Add documentation on side branch", other=True, day=4)
            git("checkout", "-q", "main")
            date = "2025-01-07T12:00:00+00:00"
            git(
                "merge", "--no-ff", "-qm", "Merge side branch", "side",
                env={**os.environ, "GIT_AUTHOR_DATE": date, "GIT_COMMITTER_DATE": date},
            )
            merged = json.loads(subprocess.check_output([*cli, git("rev-parse", "HEAD")], cwd=PROJECT, text=True))
            self.assertEqual(merged, {**EXPECTED, "NoC": 3, "DiP": 5.0, "ICT": 5.0 / 3})



if __name__ == "__main__":
    unittest.main()
