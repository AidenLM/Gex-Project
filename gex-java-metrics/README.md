# GEX Java Structure Metrics

This module implements the eight Java Structure metrics from Table 2 of Perez, Urtado and Vauttier (2023), DOI `10.1016/j.dib.2022.108842`. It returns counts for one developer in one local Git repository. The prediction model, GitHub account lookup, repository cloning, and Docker service wiring are separate responsibilities.

## Run it

Requires Python 3.10+ and Git on PATH. These instructions assume you are in the extracted directory.

```text
python -m pip install -r requirements.txt
python -m unittest discover -s tests -v
python -m gex_metrics.java_structure PATH_TO_REPO FULL_COMMIT_ID [ANOTHER_FULL_COMMIT_ID]
```

Pass lowercase full Git commit IDs already selected for the target developer. For a quick smoke test, run `git -C PATH_TO_REPO log --no-merges --format=%H` and select a commit whose author you know. In the service, the shared commit selection step maps the GitHub username to commit authors and supplies the same selected commits to the Java, Maven/Gradle, and Spring extractors. Do not send private email addresses to the model.

## Integration contract

```python
from gex_metrics.java_structure import JavaStructureError, compute_java_structure

java_counts = compute_java_structure(repo_path, selected_commit_ids)
# Merge these named keys with the other feature groups in MetricCalculator.
# Build the final model input using the column names and order saved at training time.
```

- Inputs: a local, non-shallow Git repository and the developer's selected non-merge commits for that repository. The caller chooses the reference/history and carries out identity matching. Duplicate IDs in the selection are counted once.
- Output: a dictionary of integer counts with keys `AB`, `NAB`, `CII`, `CNII`, `CE`, `CNE`, `IEI`, `INEI`. Use `CNE` internally (Table 2); map any alternate spelling once, at the model boundary, if required by the training data. Do not concatenate feature lists or fill omitted feature groups with zeros.
- Errors: an empty selection, a merge commit, shallow history, unreadable Git data, or invalid Java syntax raises `JavaStructureError`. A valid selected commit with no newly introduced types yields zero counts. Do not turn a failed extraction into an all-zero model input.

## Counting rules

| Keys | Declaration test |
| --- | --- |
| AB / NAB | Class has / does not have the `abstract` modifier |
| CII / CNII | Class has / does not have an explicit `implements` clause |
| CE / CNE | Class has / does not have an explicit superclass clause |
| IEI / INEI | Interface has / does not have an explicit interface `extends` clause |

The extractor uses Tree-sitter to compare named top-level and member declarations in Git file snapshots before and after each selected commit. It counts additions, not edits to existing types. Method-local and anonymous classes are excluded, and enum, record and annotation declarations are not counted as classes/interfaces. Explicit `extends Object` qualifies for CE; implicit inheritance from Object does not.

A file rename and a same-commit move between files with the same qualified declaration identity do not create a new type. Qualified identity uses package, enclosing names, type name and declaration kind. A renamed or repackaged declaration can therefore count as new. If the same qualified type name is repeated across multiple build modules, same-commit move detection can be ambiguous; module-level disambiguation is not implemented.

The paper describes the metrics and overall mining procedure using a modified PyDriller. These implementation choices are tested on Git fixtures but have not been benchmarked against the paper's original per-developer rows. Multiple repositories should stay separate until the team agrees on the model's aggregation policy.
