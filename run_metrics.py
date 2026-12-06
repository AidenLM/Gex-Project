"""Smoke-test the currently available GEX feature extractors together."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
import sys

from pydriller import Git

from feature_extraction.gradle_maven import GradleMavenFeatures
from feature_extraction.loc_files import LocFilesFeatures
from feature_extraction.process_metrics import ProcessFeatures
from feature_extraction.spring_architecture import SpringArchitectureError, SpringArchitectureFeatures

# This test entry point keeps the two feature branches' source layouts intact.
sys.path.insert(0, str(Path(__file__).resolve().parent / "gex-java-metrics"))
from gex_metrics.java_structure import (
    JAVA_STRUCTURE_KEYS,
    JavaStructureError,
    compute_java_structure,
    validate_commit_selection,
)


DATASET_ALIASES = {
    "AB": "NoAB",
    "NAB": "NoNAB",
    "CII": "NoCII",
    "CNII": "NoCnII",
    "CE": "NoCE",
    "CNE": "NonCE",
    "IEI": "NoIEI",
    "INEI": "NoInEI",
}


def compute_combined_metrics(repo_path, commit_ids, *, dataset_names=False):
    """Run all model feature groups from one developer's commit selection."""
    repo = Path(repo_path).resolve()
    commits = validate_commit_selection(repo, commit_ids, allow_merges=True)
    source = Git(str(repo))
    build, loc = GradleMavenFeatures(), LocFilesFeatures()
    spring, process = SpringArchitectureFeatures(), ProcessFeatures()
    code_commits = []
    try:
        for oid in commits:
            commit = source.get_commit(oid)
            process.update(commit)
            if commit.merge:
                continue
            code_commits.append(oid)
            build.update(commit)
            loc.update(commit)
            spring.update(commit)
    finally:
        source.clear()

    java = (
        compute_java_structure(repo, code_commits)
        if code_commits else dict.fromkeys(JAVA_STRUCTURE_KEYS, 0)
    )
    if dataset_names:
        java = {DATASET_ALIASES[key]: value for key, value in java.items()}
    combined = {}
    for group in (java, build.result(), loc.result(), spring.result(), process.result()):
        if combined.keys() & group.keys():
            raise RuntimeError("Feature names overlap between extractors.")
        combined.update(group)
    return combined


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("repo", type=Path)
    cli.add_argument("commit", nargs="+", help="Full IDs of the developer’s selected commits")
    cli.add_argument("--dataset-names", action="store_true", help="Use the CSV's Java column names")
    args = cli.parse_args()
    try:
        metrics = compute_combined_metrics(args.repo, args.commit, dataset_names=args.dataset_names)
    except (JavaStructureError, SpringArchitectureError) as exc:
        cli.exit(1, f"{exc}\n")
    print(json.dumps(metrics, indent=2))


if __name__ == "__main__":
    main()
