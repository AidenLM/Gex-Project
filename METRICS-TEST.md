# Combined metrics smoke test

On this integration branch the Java Structure, Maven/Gradle, lines of code, and
file-count, Spring Architecture and process extractors receive the same repository and explicit
commit selection. Merge commits contribute to process metrics only. Tests create a synthetic repository; the
extractors do not execute the Java or build files they read.

From the repository root on Windows:

```powershell
py -m pip install -r requirements-integration.txt
py -m unittest discover -s tests -v
cd gex-java-metrics
py -m unittest discover -s tests -v
cd ..
```

Run on your own repo using known full commit IDs:

```powershell
py run_metrics.py "C:\path\to\repo" FULL_COMMIT_ID ANOTHER_FULL_COMMIT_ID
```

The default output contains the eight internal Java names plus the other fifteen
feature names. Add `--dataset-names` to use the column names found in the
repository's anonymized CSV, such as `NonCE` for `CNE`. The smoke test checks
column spelling but does not choose the model's feature order or validate feature
values against historical dataset rows. Author
resolution, model inference, and Docker are outside this smoke test.


## Spring Architecture

`AddSAM` counts added lines containing supported Spring architecture markers.
`DelSAM` counts deleted marker lines. `ChurnSAM` equals added minus deleted,
so a negative value is valid. Only changed lines are counted, once per side.
Java annotations are resolved through explicit imports, Spring wildcard imports,
or fully qualified names. XML tags are recognized by their Spring namespace.
An edit to a marker line can count as both an addition and a deletion. Comments,
ordinary Java code, imports and Maven dependencies are not Spring marker lines.

The paper defines these metrics and refers to Spring architectural markers.
The implementation uses a documented annotation catalog and XML tag policy;
the exact original modified PyDriller rules are not available in the cited
MEDOS repository. These counts are tested on controlled Git commits, not
verified as an exact reproduction of the historical dataset.


## Process metrics

The adapter calls the team's `ProcessFeatures` for every selected commit, including
merges. Code metrics ignore merge changes to avoid recounting files brought in from
their parents. The process extractor's rule uses committer timestamps and divides
`DiP` by `NoC` for `ICT`; these are the team's dataset-alignment choices. The runner
returns 23 raw metrics. The model does not consume `followers`, so no GitHub call
is needed here. Prediction input ordering and the training transformations still
belong to the inference integration.
