"""
GEX feature group: Process Metrics (4)

Produces the dataset columns of Perez et al. (2023):
    NoC        -> number of commits of the developer
    DiP        -> days in project: days between the first and the last commit
    ICT        -> inter-commit time = DiP / NoC
    followers  -> GitHub followers (fetch_followers, needs the GitHub API)

Definitions used, checked against the dataset on 7 projects / 101 developers:

  * Merge commits are counted (NoC matched 78 developers with merges,
    70 without).
  * Dates are committer dates (DiP matched 79 with committer dates,
    68 with author dates). DiP is a fractional number of days.
  * ICT is DiP / NoC, not DiP / (NoC - 1): in the dataset ICT equals
    DiP / NoC exactly for 515 of 703 rows, and most other rows are the
    ones whose NoC is doubled in the dataset.
  * A developer with one commit has DiP = 0 and ICT = 0.

The authors' model drops "followers", so the model only needs NoC, DiP and
ICT. fetch_followers is here for completeness; it costs one API request.
"""

import json
import urllib.request

SECONDS_PER_DAY = 86400


class ProcessFeatures:
    def __init__(self):
        self.commits = 0
        self.first = None
        self.last = None

    def update(self, commit) -> None:
        """Add one PyDriller commit of this developer (merge commits included)."""
        self.commits += 1
        when = commit.committer_date
        if self.first is None or when < self.first:
            self.first = when
        if self.last is None or when > self.last:
            self.last = when

    def result(self) -> dict:
        if self.commits == 0:
            return {"NoC": 0, "DiP": 0.0, "ICT": 0.0}
        dip = (self.last - self.first).total_seconds() / SECONDS_PER_DAY
        return {
            "NoC": self.commits,
            "DiP": dip,
            "ICT": dip / self.commits,
        }


def fetch_followers(username: str, token: str = None) -> int:
    """Followers of a GitHub user (one REST API request).

    Pass a token to use the authenticated rate limit (5000 instead of 60
    requests an hour).
    """
    request = urllib.request.Request(
        f"https://api.github.com/users/{username}",
        headers={"Accept": "application/vnd.github+json"},
    )
    if token:
        request.add_header("Authorization", f"Bearer {token}")
    with urllib.request.urlopen(request, timeout=10) as response:
        return json.load(response)["followers"]
