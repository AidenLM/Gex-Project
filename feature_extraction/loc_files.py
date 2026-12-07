"""
GEX feature group: Lines of Code (3) + Number of Files (2)

Produces the dataset columns of Perez et al. (2023):
    AddLOC, DelLOC, churnLOC   -> lines added / deleted / (added - deleted)
    AddF,   DelF               -> files added / deleted

Definition used (checked against the dataset on Piggymetrics and
spring-petclinic at their extraction commits): only *.java files are
counted. Counting all files matched far fewer developers.

Usage: one object per developer; call update() for every commit that
belongs to that developer (the "Map GitHub username to commit authors"
card decides which commits those are), then call result().
"""

from pydriller.domain.commit import ModificationType


def is_counted(path: str) -> bool:
    """Files that take part in the LOC and file metrics."""
    return path.lower().endswith(".java")


class LocFilesFeatures:
    def __init__(self):
        self.add_loc = 0
        self.del_loc = 0
        self.add_f = 0
        self.del_f = 0

    def update(self, commit) -> None:
        """Add one PyDriller commit of this developer to the totals."""
        for f in commit.modified_files:
            # a deleted file has no new_path, an added file has no old_path
            path = f.new_path or f.old_path
            if not is_counted(path):
                continue

            self.add_loc += f.added_lines
            self.del_loc += f.deleted_lines

            if f.change_type == ModificationType.ADD:
                self.add_f += 1
            elif f.change_type == ModificationType.DELETE:
                self.del_f += 1

    def result(self) -> dict:
        return {
            "AddLOC": self.add_loc,
            "DelLOC": self.del_loc,
            "churnLOC": self.add_loc - self.del_loc,  # dataset spells it with lower-case c
            "AddF": self.add_f,
            "DelF": self.del_f,
        }
