from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory
import unittest

from gex_metrics.java_structure import JavaStructureError, compute_java_structure


class JavaStructureTest(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.repo = Path(temp.name) / "repo"
        self.repo.mkdir()
        self.git("init", "-q", "-b", "main")
        self.git("config", "user.name", "Author One")
        self.git("config", "user.email", "one@example.test")

    def git(self, *args):
        return subprocess.run(
            ["git", "-C", str(self.repo), *args],
            check=True, text=True, capture_output=True,
        ).stdout.strip()

    def write(self, file, text):
        path = self.repo / file
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")

    def commit(self, message, author=None):
        self.git("add", "-A")
        args = ["commit", "-qm", message]
        if author:
            args.append(f"--author={author}")
        self.git(*args)
        return self.git("rev-parse", "HEAD")

    def test_counts_all_eight_metrics_and_ignores_other_author(self):
        self.write("Types.java", """package demo.core;
            interface Exportable {}
            interface ReportExport extends Exportable {}
            class Base {}
            abstract class Report extends Base implements Exportable {}
        """)
        first = self.commit("Add Java types")
        self.write("Types.java", (self.repo / "Types.java").read_text().replace(
            "class Base {}", "class Base { void edited() {} }"
        ))
        edit = self.commit("Edit existing class", "Author Two <two@example.test>")
        self.write("Unrelated.java", "package demo.core; class Unrelated {}")
        self.commit("Add an unrelated class", "Author Two <two@example.test>")
        self.assertEqual(
            compute_java_structure(self.repo, [first, first]),
            {"AB": 1, "NAB": 1, "CII": 1, "CNII": 1, "CE": 1, "CNE": 1, "IEI": 1, "INEI": 1},
        )
        self.assertEqual(set(compute_java_structure(self.repo, [edit]).values()), {0})

    def test_changes_to_existing_declarations_do_not_count(self):
        self.write("Types.java", "interface I {} class Base {} class A {}")
        self.commit("Add types")
        self.write("Types.java", "interface I {} class Base {} abstract class A extends Base implements I {}")
        change = self.commit("Change class modifiers and supertypes")
        self.assertEqual(set(compute_java_structure(self.repo, [change]).values()), {0})

    def test_named_members_and_explicit_clauses(self):
        self.write("Outer.java", """package demo;
            class Outer {
                abstract class Inner extends Object implements Runnable {}
                interface LocalContract extends Runnable {}
                void f() { class MethodLocal {} }
            }
            enum State { OPEN } record Input(int value) {}
            @interface Marker {}
        """)
        result = compute_java_structure(self.repo, [self.commit("Add nested types")])
        self.assertEqual(result, {"AB": 1, "NAB": 1, "CII": 1, "CNII": 1,
                                  "CE": 1, "CNE": 1, "IEI": 1, "INEI": 0})

    def test_file_rename_and_same_package_split_do_not_count_as_new_types(self):
        self.write("A.java", "package demo.core; class A {} class Inner {}")
        self.commit("Add types")
        self.git("mv", "A.java", "Renamed.java")
        rename = self.commit("Rename file")
        self.write("Renamed.java", "package demo.core; class A {}")
        self.write("Inner.java", "package demo. /* comment */ core; class Inner {}")
        split = self.commit("Move an existing declaration to another file")
        self.assertEqual(set(compute_java_structure(self.repo, [rename, split]).values()), {0})

    def test_snapshot_is_git_data_not_current_worktree(self):
        self.write("A.java", "class A {}")
        oid = self.commit("Add class")
        self.write("A.java", "broken Java in the working directory")
        self.assertEqual(compute_java_structure(self.repo, (c for c in [oid]))["NAB"], 1)

    def test_empty_selection_is_distinct_from_non_java_commit(self):
        self.write("README.md", "# Demo")
        oid = self.commit("Documentation only")
        with self.assertRaisesRegex(JavaStructureError, "No commits"):
            compute_java_structure(self.repo, [])
        self.assertEqual(set(compute_java_structure(self.repo, [oid]).values()), {0})

    def test_unparseable_commit_does_not_emit_partial_metrics(self):
        self.write("Broken.java", "class Broken {")
        oid = self.commit("Include malformed file")
        with self.assertRaisesRegex(JavaStructureError, "Broken.java.*parse"):
            compute_java_structure(self.repo, [oid])

    def test_ref_and_non_commit_object_are_rejected(self):
        self.write("README.md", "# Demo")
        self.commit("Add README")
        with self.assertRaisesRegex(JavaStructureError, "full"):
            compute_java_structure(self.repo, ["HEAD"])
        blob = self.git("rev-parse", "HEAD:README.md")
        with self.assertRaises(JavaStructureError):
            compute_java_structure(self.repo, [blob])

    def test_shallow_clone_is_rejected(self):
        self.write("A.java", "class A {}")
        self.commit("Add A")
        self.write("B.java", "class B {}")
        head = self.commit("Add B")
        target = self.repo.parent / "shallow"
        subprocess.run(
            ["git", "clone", "-q", "--depth", "1", self.repo.as_uri(), str(target)],
            check=True, capture_output=True,
        )
        with self.assertRaisesRegex(JavaStructureError, "shallow"):
            compute_java_structure(target, [head])

    def test_merge_must_be_resolved_to_the_shared_non_merge_policy(self):
        self.write("A.java", "class A {}")
        self.commit("Add A")
        self.git("checkout", "-qb", "other")
        self.write("B.java", "class B {}")
        self.commit("Add B")
        self.git("checkout", "-q", "main")
        self.write("C.java", "class C {}")
        self.commit("Add C")
        self.git("merge", "-qm", "Merge other", "other")
        with self.assertRaisesRegex(JavaStructureError, "Merge commit"):
            compute_java_structure(self.repo, [self.git("rev-parse", "HEAD")])


if __name__ == "__main__":
    unittest.main()
