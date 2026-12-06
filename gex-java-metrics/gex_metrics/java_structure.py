"""Extract the eight Java Structure metrics for one developer in one Git repo."""

from __future__ import annotations

from collections import Counter
from collections.abc import Iterable
from functools import lru_cache
import argparse
import json
import os
from pathlib import Path
import re
import subprocess

import tree_sitter_java
from tree_sitter import Language, Parser

JAVA_STRUCTURE_KEYS = ("AB", "NAB", "CII", "CNII", "CE", "CNE", "IEI", "INEI")
_TYPE_NODES = {
    "class_declaration",
    "interface_declaration",
    "enum_declaration",
    "record_declaration",
    "annotation_type_declaration",
}
_Identity = tuple[bytes, tuple[bytes, ...], str]


class JavaStructureError(RuntimeError):
    """The selected Git history or Java source cannot be analyzed."""


def _git(repo: Path, *args: str, stdin: bytes | None = None) -> bytes:
    try:
        return subprocess.run(
            ["git", "--no-replace-objects", "-C", str(repo), *args],
            input=stdin,
            capture_output=True,
            check=True,
        ).stdout
    except FileNotFoundError as exc:
        raise JavaStructureError("Git was not found on PATH.") from exc
    except subprocess.CalledProcessError as exc:
        reason = exc.stderr.decode("utf-8", errors="replace").strip()
        raise JavaStructureError(f"git {args[0]} failed: {reason}") from exc


def validate_commit_selection(
    repo: Path, commit_ids: Iterable[str], *, allow_merges: bool = False,
) -> list[str]:
    """Validate full commit IDs in a non-shallow repository."""
    if isinstance(commit_ids, str):
        raise JavaStructureError("Pass a collection of full commit IDs.")
    commits = list(dict.fromkeys(commit_ids))
    if not commits:
        raise JavaStructureError("No commits were selected for the developer.")

    sha = _git(repo, "rev-parse", "--show-object-format").strip()
    length = {b"sha1": 40, b"sha256": 64}.get(sha)
    if length is None:
        raise JavaStructureError(f"Unsupported Git object format: {sha!r}.")
    if any(not re.fullmatch(rf"[0-9a-f]{{{length}}}", oid) for oid in commits):
        raise JavaStructureError(f"Commit IDs must be full {length}-character lowercase Git hashes.")
    if _git(repo, "rev-parse", "--is-shallow-repository").strip() == b"true":
        raise JavaStructureError("Use a full clone; shallow history can undercount commits.")

    lines = _git(
        repo, "rev-list", "--no-walk=unsorted", "--parents", "--stdin",
        stdin=("\n".join(commits) + "\n").encode("ascii"),
    ).decode("ascii").splitlines()
    history = {parts[0]: parts[1:] for line in lines if (parts := line.split())}
    if set(history) != set(commits):
        raise JavaStructureError("The selection contains objects that are not commits.")
    for oid in commits:
        if not allow_merges and len(history[oid]) > 1:
            raise JavaStructureError(f"Merge commit {oid[:12]} is not supported; select non-merge commits.")
    return commits


def _declarations(parser: Parser, source: bytes) -> dict[_Identity, tuple[str, ...]]:
    """Read named top-level and member types; classify explicit declarations."""
    root = parser.parse(source).root_node
    if root.has_error:
        raise JavaStructureError("Tree-sitter could not parse the Java source without errors.")

    def qualified_name(node) -> bytes:
        if node.type == "identifier":
            return node.text
        return qualified_name(node.child_by_field_name("scope")) + b"." + node.child_by_field_name("name").text

    def package_name() -> bytes:
        for child in root.named_children:
            if child.type == "package_declaration":
                for name in child.named_children:
                    if name.type in ("identifier", "scoped_identifier"):
                        return qualified_name(name)
        return b""

    package = package_name()
    declared: dict[_Identity, tuple[str, ...]] = {}

    def visit(container, scope: tuple[bytes, ...] = ()) -> None:
        for node in container.named_children:
            if node.type == "enum_body_declarations":
                visit(node, scope)
            if node.type not in _TYPE_NODES:
                continue
            name = (*scope, node.child_by_field_name("name").text)
            identity = package, name, node.type
            if node.type == "class_declaration":
                modifiers = next((c for c in node.children if c.type == "modifiers"), None)
                abstract = modifiers is not None and any(c.type == "abstract" for c in modifiers.children)
                declared[identity] = (
                    "AB" if abstract else "NAB",
                    "CII" if node.child_by_field_name("interfaces") is not None else "CNII",
                    "CE" if node.child_by_field_name("superclass") is not None else "CNE",
                )
            elif node.type == "interface_declaration":
                extends = any(c.type == "extends_interfaces" for c in node.named_children)
                declared[identity] = ("IEI" if extends else "INEI",)
            body = node.child_by_field_name("body")
            if body is not None:
                visit(body, name)

    visit(root)
    return declared


def compute_java_structure(repo_path: str | Path, commit_ids: Iterable[str]) -> dict[str, int]:
    """Return AB, NAB, CII, CNII, CE, CNE, IEI and INEI for selected commits.

    The caller resolves the developer identity and selects the commits. The
    repository may be bare; analysis reads Git blobs without running Java code.
    """
    repo = Path(repo_path).resolve()
    commits = validate_commit_selection(repo, commit_ids)
    parser = Parser(Language(tree_sitter_java.language()))
    totals = dict.fromkeys(JAVA_STRUCTURE_KEYS, 0)

    @lru_cache(maxsize=256)
    def load(blob: bytes) -> dict[_Identity, tuple[str, ...]]:
        return _declarations(parser, _git(repo, "cat-file", "blob", blob.decode("ascii")))

    def read_java(mode: bytes, blob: bytes, path: bytes, oid: str) -> dict[_Identity, tuple[str, ...]]:
        if not (mode in (b"100644", b"100755") and path.endswith(b".java")):
            return {}
        try:
            return load(blob)
        except JavaStructureError as exc:
            raise JavaStructureError(f"{oid[:12]} {os.fsdecode(path)!r}: {exc}") from exc

    for oid in commits:
        raw = _git(
            repo, "diff-tree", "--root", "--no-commit-id", "--no-abbrev",
            "--find-renames", "-r", "--raw", "-z", oid, "--",
        )
        entries = iter(raw.split(b"\0")[:-1])
        removed: Counter[_Identity] = Counter()
        added: dict[_Identity, list[tuple[str, ...]]] = {}
        for entry in entries:
            old_mode, new_mode, old_blob, new_blob, status = entry[1:].split()
            old_path = next(entries)
            new_path = next(entries) if status.startswith((b"R", b"C")) else old_path
            if old_blob == new_blob and old_mode == new_mode and old_path.endswith(b".java") == new_path.endswith(b".java"):
                continue
            before = read_java(old_mode, old_blob, old_path, oid)
            after = read_java(new_mode, new_blob, new_path, oid)
            removed.update(before.keys() - after.keys())
            for identity in after.keys() - before.keys():
                added.setdefault(identity, []).append(after[identity])
        # Match declarations relocated between files in the same package and commit.
        for identity, declarations in added.items():
            for metrics in declarations[removed[identity]:]:
                for metric in metrics:
                    totals[metric] += 1
    return totals


def _main() -> None:
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("repository", type=Path)
    cli.add_argument("commit", nargs="+", help="full IDs of the developer's selected non-merge commits")
    args = cli.parse_args()
    try:
        metrics = compute_java_structure(args.repository, args.commit)
    except JavaStructureError as exc:
        cli.exit(1, f"{exc}\n")
    print(json.dumps(metrics, indent=2))


if __name__ == "__main__":
    _main()
