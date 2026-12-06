from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory
import unittest

from tree_sitter import Language, Parser
import tree_sitter_java

from feature_extraction.spring_architecture import SpringArchitectureError, _java_lines, _xml_lines
from run_metrics import compute_combined_metrics


class SpringArchitectureTest(unittest.TestCase):
    def test_resolves_spring_annotations_without_counting_imports_or_comments(self):
        parser = Parser(Language(tree_sitter_java.language()))
        source = b"""import org.springframework.stereotype.*;
import com.example.Service;
// @Component
@Service class LocalService {}
@Component
@org.springframework.context.annotation.Configuration class Configuration {
    String example = "@Bean";
}
"""
        self.assertEqual(_java_lines(parser, source), {5, 6})

    def test_xml_namespace_not_element_name_determines_marker(self):
        source = b"""<config xmlns:s="http://www.springframework.org/schema/beans">
  <bean id="not-spring"/>
  <!-- <s:bean id="comment"/> -->
  <s:bean
    id="spring"/>
</config>
"""
        self.assertEqual(_xml_lines(source), {4, 5})
        self.assertEqual(_xml_lines(b'<project><artifactId>spring</artifactId></project>'), set())
        with self.assertRaisesRegex(SpringArchitectureError, "DOCTYPE"):
            _xml_lines(b'<!DOCTYPE beans><beans xmlns="http://www.springframework.org/schema/beans"/>')

    def test_git_additions_edits_and_deletions_only_from_selected_commits(self):
        with TemporaryDirectory() as tmp:
            repo = Path(tmp)

            def git(*args):
                return subprocess.run(
                    ["git", "-C", str(repo), *args], check=True, text=True, capture_output=True,
                ).stdout.strip()

            def commit(message, author=None):
                git("add", "-A")
                args = ["commit", "-qm", message]
                if author:
                    args.append(f"--author={author}")
                git(*args)
                return git("rev-parse", "HEAD")

            git("init", "-q", "-b", "main")
            git("config", "user.name", "Developer One")
            git("config", "user.email", "one@example.test")
            java = """import org.springframework.context.annotation.Bean;
import org.springframework.context.annotation.Configuration;
@Configuration
class App {
    @Bean(name =
        "old")
    Object item() { return null; }
}
"""
            xml = """<beans xmlns="http://www.springframework.org/schema/beans">
  <bean id="old" class="App"/>
</beans>
"""
            (repo / "App.java").write_text(java, encoding="utf-8")
            (repo / "beans.xml").write_text(xml, encoding="utf-8")
            (repo / "pom.xml").write_text(
                "<project><groupId>org.springframework</groupId></project>\n", encoding="utf-8",
            )
            first = commit("Add Spring configuration")
            (repo / "App.java").write_text(
                java.replace('"old"', '"new"').replace("return null;", 'return "@Bean";'), encoding="utf-8",
            )
            (repo / "beans.xml").write_text(
                xml.replace('  <bean id="old" class="App"/>\n', ''), encoding="utf-8",
            )
            second = commit("Edit a Spring annotation and remove a bean")
            (repo / "Other.java").write_text(
                "@org.springframework.stereotype.Service class Other {}\n", encoding="utf-8",
            )
            commit("Other developer adds a Spring service", "Developer Two <two@example.test>")

            def spring(commits):
                values = compute_combined_metrics(repo, commits)
                return tuple(values[key] for key in ("AddSAM", "DelSAM", "ChurnSAM"))

            self.assertEqual(spring([first]), (6, 0, 6))
            self.assertEqual(spring([second]), (1, 2, -1))
            self.assertEqual(spring([first, second, first]), (7, 2, 5))


if __name__ == "__main__":
    unittest.main()
