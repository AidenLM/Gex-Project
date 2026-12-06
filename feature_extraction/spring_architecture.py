"""Count changed lines containing supported Spring architecture markers."""

from bisect import bisect_right
from functools import lru_cache
import re
from xml.parsers import expat

from tree_sitter import Language, Parser
import tree_sitter_java

# Explicit catalog. Matching the resolved type avoids counting user-defined
# annotations such as com.acme.Service. Extend the catalog with reviewed markers.
_ANNOTATIONS = {
    "beans.factory.annotation": "Autowired Qualifier Value",
    "boot.autoconfigure": "SpringBootApplication EnableAutoConfiguration",
    "boot.context.properties": "ConfigurationProperties EnableConfigurationProperties ConfigurationPropertiesScan",
    "context.annotation": (
        "Bean ComponentScan Conditional Configuration DependsOn Import ImportResource "
        "Lazy Primary Profile PropertySource Scope"
    ),
    "stereotype": "Component Controller Repository Service",
    "transaction.annotation": "EnableTransactionManagement Transactional",
    "web.bind.annotation": (
        "RestController ControllerAdvice RestControllerAdvice RequestMapping "
        "GetMapping PostMapping PutMapping PatchMapping DeleteMapping"
    ),
}
_BY_SHORT_NAME = {
    name: f"org.springframework.{package}.{name}"
    for package, names in _ANNOTATIONS.items()
    for name in names.split()
}
_SPRING_XML = re.compile(rb"https?://www\.springframework\.org/schema/")
_XML_SEPARATOR = " "
_TAG_END = re.compile(rb"""(?:[^'"<>]|"[^"]*"|'[^']*')*>""")


class SpringArchitectureError(RuntimeError):
    """A file with potential Spring markers could not be analyzed."""


def _java_lines(parser, data):
    root = parser.parse(data).root_node
    if root.has_error:
        raise SpringArchitectureError("Tree-sitter could not parse Java source.")

    def walk(node):
        yield node
        for child in node.named_children:
            yield from walk(child)

    def qualified(node):
        if node.type == "identifier":
            return node.text.decode("utf-8")
        return ".".join((
            qualified(node.child_by_field_name("scope")),
            qualified(node.child_by_field_name("name")),
        ))

    imports, wildcard_imports, local_types = {}, set(), set()
    for node in root.named_children:
        if node.type != "import_declaration" or any(c.type == "static" for c in node.children):
            continue
        name = next((c for c in node.named_children if c.type in ("identifier", "scoped_identifier")), None)
        if name is None:
            continue
        path = qualified(name)
        if any(c.type == "asterisk" for c in node.named_children):
            wildcard_imports.add(path)
        else:
            imports[path.rsplit(".", 1)[-1]] = path
    for node in walk(root):
        if node.type in (
            "annotation_type_declaration", "class_declaration", "interface_declaration",
            "enum_declaration", "record_declaration",
        ):
            name = node.child_by_field_name("name")
            if name is not None:
                local_types.add(name.text.decode("utf-8"))

    def is_marker(name):
        short = name.rsplit(".", 1)[-1]
        expected = _BY_SHORT_NAME.get(short)
        if not expected:
            return False
        if "." in name:
            return expected == name
        if name in local_types:
            return False
        if name in imports:
            return imports[name] == expected
        return expected.rsplit(".", 1)[0] in wildcard_imports

    def token_lines(node):
        if node.type in ("line_comment", "block_comment"):
            return
        if node.child_count:
            for child in node.children:
                yield from token_lines(child)
            return
        start, end = node.start_point, node.end_point
        live_end = end.row if end.column else end.row - 1
        yield from range(start.row + 1, live_end + 2)

    lines = set()
    for node in walk(root):
        if node.type in ("annotation", "marker_annotation"):
            name = node.child_by_field_name("name")
            if name is not None and is_marker(qualified(name)):
                lines.update(token_lines(node))
    return frozenset(lines)


def _xml_lines(data):
    if not _SPRING_XML.search(data):
        return frozenset()
    parser = expat.ParserCreate(namespace_separator=_XML_SEPARATOR)
    lines, stack = set(), []
    offsets = [0] + [m.end() for m in re.finditer(rb"\n", data)]
    source_lines = data.split(b"\n")

    def mark(start, stop):
        first = bisect_right(offsets, start)
        last = bisect_right(offsets, stop - 1)
        lines.update(n for n in range(first, last + 1) if source_lines[n - 1].strip())

    def tag_end(start):
        match = _TAG_END.match(data, start + 1)
        if not match:
            raise SpringArchitectureError("Could not locate a Spring XML tag.")
        return match.end()

    def start(name, attrs):
        offset = parser.CurrentByteIndex
        uri, _, _ = name.partition(_XML_SEPARATOR)
        spring = uri.startswith((
            "http://www.springframework.org/schema/", "https://www.springframework.org/schema/",
        ))
        end = tag_end(offset)
        self_closing = data[offset:end - 1].rstrip().endswith(b"/")
        stack.append((spring, self_closing))
        if spring:
            mark(offset, end)

    def end(_name):
        spring, self_closing = stack.pop()
        if spring and not self_closing:
            offset = parser.CurrentByteIndex
            mark(offset, tag_end(offset))

    def reject_doctype(*_args):
        raise SpringArchitectureError("Spring XML with a DOCTYPE is not supported.")

    parser.StartElementHandler = start
    parser.EndElementHandler = end
    parser.StartDoctypeDeclHandler = reject_doctype
    try:
        parser.Parse(data, True)
    except expat.ExpatError as exc:
        raise SpringArchitectureError(f"Invalid Spring XML: {exc}") from exc
    return frozenset(lines)


def _file_kind(path):
    _, dot, extension = (path or "").lower().rpartition(".")
    return extension if dot and extension in ("java", "xml") else None


class SpringArchitectureFeatures:
    """Consume the caller's selected PyDriller commits and count changed lines."""

    def __init__(self):
        self._add = 0
        self._delete = 0
        parser = Parser(Language(tree_sitter_java.language()))

        @lru_cache(maxsize=128)
        def markers(kind, data):
            return _java_lines(parser, data) if kind == "java" else _xml_lines(data)

        self._markers = markers

    def update(self, commit):
        added = deleted = 0
        for file in commit.modified_files:
            old_kind = _file_kind(file.old_path)
            new_kind = _file_kind(file.new_path)
            if not old_kind and not new_kind:
                continue
            changes = file.diff_parsed
            for side, kind, path in (
                ("added", new_kind, file.new_path),
                ("deleted", old_kind, file.old_path),
            ):
                if not kind or not changes[side]:
                    continue
                data = file.content if side == "added" else file.content_before
                try:
                    if data is None:
                        raise SpringArchitectureError("Changed source snapshot is unavailable.")
                    count = len(self._markers(kind, data) & {number for number, _ in changes[side]})
                except SpringArchitectureError as exc:
                    raise SpringArchitectureError(f"{commit.hash[:12]} {path}: {exc}") from exc
                if side == "added":
                    added += count
                else:
                    deleted += count
        self._add += added
        self._delete += deleted

    def result(self):
        return {"AddSAM": self._add, "DelSAM": self._delete, "ChurnSAM": self._add - self._delete}
