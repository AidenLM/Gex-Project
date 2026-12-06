# Combined metrics smoke test

On this integration branch the Java Structure, Maven/Gradle, lines of code, and
file-count extractors all receive the same local repository and the same explicit
list of full non-merge commit IDs. Tests create a synthetic repository; the
extractors do not execute the Java or build files they read.

From the repository root on Windows:

```powershell
py -m pip install -r requirements-integration.txt
py -m unittest discover -s tests -v
py -m unittest discover -s gex-java-metrics/tests -v
```

Run on your own repo using known full commit IDs:

```powershell
py run_metrics.py "C:\path\to\repo" FULL_COMMIT_ID ANOTHER_FULL_COMMIT_ID
```

The default output contains the eight internal Java names plus the other nine
feature names. Add `--dataset-names` to use the column names found in the
repository's anonymized CSV, such as `NonCE` for `CNE`. The smoke test checks
column spelling but does not choose the model's feature order or validate feature
values against historical dataset rows. Spring, process metrics, author
resolution, model inference, and Docker are outside this smoke test.
