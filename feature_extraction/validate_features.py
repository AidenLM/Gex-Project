"""
Compare our feature extractors with the published dataset.

    python validate_features.py <repo_path> <project_name> <dataset_csv>

The repo must be checked out at the project's extraction commit
(Table 4 of Perez et al., 2023). Dataset developers are anonymised as
md5(lower-case name without spaces), so we group commits the same way.
New feature groups only need to be added to EXTRACTORS.
"""
import hashlib
import math
import sys
from collections import defaultdict

import pandas as pd
from pydriller import Repository

from gradle_maven import GradleMavenFeatures
from loc_files import LocFilesFeatures
from process_metrics import ProcessFeatures

EXTRACTORS = [LocFilesFeatures, GradleMavenFeatures, ProcessFeatures]


def anon(name: str) -> str:
    return hashlib.md5(name.lower().replace(" ", "").encode()).hexdigest()


def main(repo_path, project, csv_path):
    devs = defaultdict(lambda: [cls() for cls in EXTRACTORS])
    for commit in Repository(repo_path).traverse_commits():
        for extractor in devs[anon(commit.author.name)]:
            extractor.update(commit)

    data = pd.read_csv(csv_path)
    data = data[data.project == project]

    exact = defaultdict(int)
    for _, row in data.iterrows():
        ours = {}
        for extractor in devs[row.name_without_spaces]:
            ours.update(extractor.result())
        # DiP and ICT are fractional days: allow ~1.5 minutes of rounding
        diff = {c: (round(v, 3), round(float(row[c]), 3)) for c, v in ours.items()
                if not math.isclose(v, row[c], abs_tol=1e-3)}
        for c in ours:
            exact[c] += c not in diff
        if diff:
            print(row.name_without_spaces[:8], "ours vs dataset:", diff)

    print(f"\n{project}: {len(data)} developers")
    for c, n in exact.items():
        print(f"  {c:9s} exact match {n}/{len(data)}")


if __name__ == "__main__":
    main(*sys.argv[1:4])
