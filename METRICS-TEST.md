# Combined metrics smoke test

On this integration branch the Java Structure, Maven/Gradle, lines of code, and
file-count and Spring Architecture extractors all receive the same local repository and the same explicit
list of full non-merge commit IDs. Tests create a synthetic repository; the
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

The default output contains the eight internal Java names plus the other twelve
feature names. Add `--dataset-names` to use the column names found in the
repository's anonymized CSV, such as `NonCE` for `CNE`. The smoke test checks
column spelling but does not choose the model's feature order or validate feature
values against historical dataset rows. Process metrics, author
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
