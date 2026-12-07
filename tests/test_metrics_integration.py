import csv
import os
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory
import unittest

from run_metrics import compute_combined_metrics


class MetricsIntegrationTest(unittest.TestCase):
    def test_shared_git_history_is_used_for_all_features(self):
        with TemporaryDirectory() as tmp:
            repo = Path(tmp)

            def git(*args, env=None):
                return subprocess.run(
                    ["git", "-C", str(repo), *args], check=True,
                    capture_output=True, text=True, env=env,
                ).stdout.strip()

            def commit(message, author=None, day=1):
                git("add", "-A")
                args = ["commit", "-qm", message]
                if author:
                    args.append(f"--author={author}")
                date = f"2025-01-{day:02d}T12:00:00+00:00"
                git(*args, env={**os.environ, "GIT_AUTHOR_DATE": date, "GIT_COMMITTER_DATE": date})
                return git("rev-parse", "HEAD")

            git("init", "-q", "-b", "main")
            git("config", "user.name", "Developer One")
            git("config", "user.email", "one@example.test")
            (repo / "Types.java").write_text(
                "interface Printable {}\n"
                "class Base {}\n"
                "abstract class Report extends Base implements Printable {}\n",
                encoding="utf-8",
            )
            (repo / "pom.xml").write_text("<project>\n</project>\n", encoding="utf-8")
            first = commit("Add Java types and Maven build")
            (repo / "Unrelated.java").write_text("class Unrelated {}\n", encoding="utf-8")
            (repo / "build.gradle").write_text("plugins { id 'java' }\n", encoding="utf-8")
            other = commit("Another author's changes", "Developer Two <two@example.test>")
            (repo / "pom.xml").write_text(
                "<project>\n  <artifactId>demo</artifactId>\n</project>\n",
                encoding="utf-8",
            )
            second = commit("Add Maven project name", day=5)

            expected = {
                "AB": 1, "NAB": 1, "CII": 1, "CNII": 1, "CE": 1, "CNE": 1, "IEI": 0, "INEI": 1,
                "AddLGM": 3, "DelLGM": 0, "ChurnGM": 3, "NoMGM": 1,
                "AddLOC": 3, "DelLOC": 0, "churnLOC": 3, "AddF": 1, "DelF": 0,
                "AddSAM": 0, "DelSAM": 0, "ChurnSAM": 0,
                "NoC": 2, "DiP": 4.0, "ICT": 2.0,
            }
            self.assertEqual(compute_combined_metrics(repo, [first, second, first]), expected)
            self.assertEqual(compute_combined_metrics(repo, [other])["NAB"], 1)
            names = compute_combined_metrics(repo, [first, second], dataset_names=True)
            data = Path(__file__).resolve().parents[1] / "feature_extraction/data/dataset_dev_anonymized.csv"
            with data.open(encoding="utf-8", newline="") as f:
                columns = next(csv.reader(f))
            self.assertEqual(len(names), 23)
            self.assertEqual(names["NonCE"], expected["CNE"])
            self.assertTrue(names.keys() <= set(columns))


if __name__ == "__main__":
    unittest.main()
