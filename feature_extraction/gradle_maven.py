"""
GEX feature group: Gradle/Maven Structure (4)

Produces the dataset columns of Perez et al. (2023):
    AddLGM, DelLGM  -> lines added / deleted in Gradle or Maven build files
    ChurnGM         -> AddLGM - DelLGM (the dataset drops the "L" in this name)
    NoMGM           -> number of Gradle or Maven modules created

Definitions used, checked against the dataset on 7 projects / 101 developers
(Piggymetrics, spring-petclinic, problem-spring-web, jetcache, spring-social,
spring-social-facebook, spring-social-linkedin):

  * Build file = a file named pom.xml or build.gradle (build.gradle.kts is
    accepted too, for newer Kotlin-DSL projects). settings.gradle,
    gradle.properties, other *.gradle scripts and the wrapper files are NOT
    counted: adding them lowered the match rate.
  * A module is created when a new build file is added, in any folder
    (root included). This matched NoMGM for 100 of 101 developers.

Known gap: AddLGM/DelLGM match exactly for only 14 of the 38 developers who
touched build files; for heavy contributors the dataset values are much
smaller than a plain line count. See the validation card.
"""

import os

from pydriller.domain.commit import ModificationType

BUILD_FILES = {"pom.xml", "build.gradle", "build.gradle.kts"}


def is_build_file(path: str) -> bool:
    return os.path.basename(path).lower() in BUILD_FILES


class GradleMavenFeatures:
    def __init__(self):
        self.add_lines = 0
        self.del_lines = 0
        self.modules_created = 0

    def update(self, commit) -> None:
        """Add one PyDriller commit of this developer to the totals."""
        for f in commit.modified_files:
            path = f.new_path or f.old_path
            if not is_build_file(path):
                continue

            self.add_lines += f.added_lines
            self.del_lines += f.deleted_lines

            # a new pom.xml / build.gradle = a new Maven/Gradle module
            if f.change_type == ModificationType.ADD:
                self.modules_created += 1

    def result(self) -> dict:
        return {
            "AddLGM": self.add_lines,
            "DelLGM": self.del_lines,
            "ChurnGM": self.add_lines - self.del_lines,
            "NoMGM": self.modules_created,
        }
