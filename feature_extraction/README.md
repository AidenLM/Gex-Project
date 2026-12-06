# Feature extraction

Computes the developer metrics of Perez et al. (2023) from a cloned repository with PyDriller.
Column names match `data/dataset_dev_anonymized.csv`, so the output can be fed to the model directly.

| File | Trello card | Dataset columns |
|---|---|---|
| `loc_files.py` | Lines of Code, Number of files | AddLOC, DelLOC, churnLOC, AddF, DelF |
| `gradle_maven.py` | Gradle/Maven Structure | AddLGM, DelLGM, ChurnGM, NoMGM |
| `process_metrics.py` | Process Metrics | NoC, DiP, ICT (+ `fetch_followers` via GitHub API) |
| `validate_features.py` | Validate features against dataset | compares our values with the dataset |

## Interface

Every feature group is a class with the same two methods, so new groups (Java structure, process
metrics, Spring architecture) can plug into the same loop:

```python
from pydriller import Repository
from loc_files import LocFilesFeatures
from gradle_maven import GradleMavenFeatures
from process_metrics import ProcessFeatures

extractors = [LocFilesFeatures(), GradleMavenFeatures(), ProcessFeatures()]
for commit in Repository("path/or/url").traverse_commits():
    if commit_belongs_to_applicant(commit):   # "Map GitHub username to commit authors" card
        for e in extractors:
            e.update(commit)

features = {}
for e in extractors:
    features.update(e.result())
```

To validate a new group, add its class to `EXTRACTORS` in `validate_features.py`.

## Definitions (checked against the dataset)

The papers define these metrics in one line each, so we tested candidate rules against the
published values (7 projects, 101 developers, each cloned at its extraction commit).

- **LOC and files:** only `*.java` files count. Counting all files matched far fewer developers.
- **Gradle/Maven lines:** only `pom.xml` and `build.gradle` (`build.gradle.kts` added for newer
  projects). `settings.gradle`, `gradle.properties` and wrapper files lowered the match rate.
- **NoMGM:** a module is created when a new `pom.xml` / `build.gradle` is added, in any folder.
  Matches 100 of 101 developers.
- **NoC:** all commits of the developer, merge commits included (78/101 exact; 70 without merges).
- **DiP:** days between the first and last commit, fractional, using committer dates (79/101 exact;
  68 with author dates).
- **ICT:** DiP / NoC, not DiP / (NoC - 1). The dataset satisfies ICT = DiP / NoC exactly in 515 of 703
  rows; most of the others are rows whose NoC is doubled. 78/101 exact.
- **followers:** one GitHub API request (`fetch_followers`). The model does not use it.
- **Developer anonymisation:** `name_without_spaces` = md5(lower-case author name without spaces).
  `validate_features.py` uses this to match dataset rows to real commit authors.
- The model notebook of the authors drops `followers`, so the model uses 23 features, not 24.

## Known gaps

- AddLOC/DelLOC and AddLGM/DelLGM do not match every developer. For some developers the dataset
  holds exactly 2x our values (commits counted twice, probably by the authors' GitHub identity
  mapping); for heavy contributors the Gradle/Maven line counts in the dataset are much smaller
  than a plain line count. We tested other file sets, sub-module-only build files, XML-tag
  filters, first-parent history and whitespace-insensitive diffs: none explained it. The authors
  used a modified PyDriller that is not published; asking them for it is the fastest fix.

Results on spring-petclinic (24 developers, exact matches): NoMGM 24, AddF/DelF 21, DiP 21,
ICT 20, NoC 19, AddLGM/DelLGM 19, DelLOC 16, AddLOC 14.

## Run

Needs Python 3.9+ and Git (PyDriller calls git, so the evaluation server's Docker image must
include it).

```
pip install -r requirements.txt
git clone https://github.com/sqshq/piggymetrics.git repos/piggymetrics
git -C repos/piggymetrics checkout fd5ee3c555ea9cd6067eacf3f2a3e8b85fe4fe77
python validate_features.py repos/piggymetrics Piggymetrics data/dataset_dev_anonymized.csv
```

On Windows, `run_demo.bat` does all of this in a local `.venv` and also runs spring-petclinic.

Extraction commits (Table 4 of Perez et al., 2023) for other projects:

| project (dataset name) | repo | extraction commit |
|---|---|---|
| Piggymetrics | sqshq/piggymetrics | fd5ee3c555ea9cd6067eacf3f2a3e8b85fe4fe77 |
| spring-petclinic | spring-projects/spring-petclinic | 8b1ac6736e3347f34d79620170983fc4c99746cb |
| problem-spring-web | zalando/problem-spring-web | 6f0c9bbb7d7e6f9a7af5b1c7c92cdd9d3cd3edeb |
| jetcache | alibaba/jetcache | c549655f4fbf17eadf42c3a4bd266dee79fad8bc |
| spring-social | spring-projects/spring-social | e41cfecb288022b83c79413b58f52511c3c9d4fc |
| spring-social-facebook | spring-projects/spring-social-facebook | ae2234d94367eaa3adbba251ec7790d5ba7ffa41 |
| spring-social-linkedin | spring-projects/spring-social-linkedin | 0c181af6e5751a7588989415909d0ffaf1b79946 |

## Dataset licence

`data/dataset_dev_anonymized.csv` is copied from https://github.com/qperez/MEDOS (GPL-3.0),
published with Perez, Urtado & Vauttier (2022, ENASE; 2023, Data in Brief 46, 108842).
