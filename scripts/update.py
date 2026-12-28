"""Refresh the year-to-date profile using GitHub CLI and the Python standard library."""

import json
import re
import subprocess
from datetime import datetime, timezone
from pathlib import Path

from chart import Activity, render

ROOT = Path(__file__).resolve().parents[1]
OWNER = "TimaBessilin"
QUERY = """
query($login: String!, $start: DateTime!, $end: DateTime!) {
  user(login: $login) {
    contributionsCollection(from: $start, to: $end) {
      contributionCalendar {
        totalContributions
        weeks { contributionDays { date contributionCount } }
      }
    }
  }
}
"""


def api(*args):
    result = subprocess.run(
        ["gh", "api", *args], capture_output=True, check=True, text=True, timeout=60
    )
    return json.loads(result.stdout)


def fetch(now):
    year = now.year
    response = api(
        "graphql",
        "-f",
        f"query={QUERY}",
        "-f",
        f"login={OWNER}",
        "-f",
        f"start={year}-01-01T00:00:00Z",
        "-f",
        f"end={now.strftime('%Y-%m-%dT%H:%M:%SZ')}",
    )
    if response.get("errors"):
        raise ValueError("GitHub returned an incomplete GraphQL response")
    calendar = response["data"]["user"]["contributionsCollection"][
        "contributionCalendar"
    ]
    repos = api(f"users/{OWNER}", "--jq", ".public_repos")
    return Activity(now.date(), calendar, repos)


def readme(text, activity):
    # Only the chart's link and alternative text are generated.
    year = activity.today.year
    url = f"https://github.com/{OWNER}?tab=overview&amp;from={year}-01-01&amp;to={year}-12-31"
    text, links = re.subn(
        r'<a href="https://github.com/[^"]+">', f'<a href="{url}">', text
    )
    text, labels = re.subn(
        r'src="\./art/wide\.svg" alt="[^"]+"',
        f'src="./art/wide.svg" alt="{activity.summary}"',
        text,
    )
    if links != 1 or labels != 1:
        raise ValueError("Expected exactly one linked activity graphic in README.md")
    return text


def main():
    activity = fetch(datetime.now(timezone.utc))
    print(activity.summary)
    path = ROOT / "README.md"
    outputs = {path: readme(path.read_text(), activity)}
    for size in ("small", "medium", "wide"):
        for dark in (False, True):
            name = size + ("-dark" if dark else "") + ".svg"
            outputs[ROOT / "art" / name] = render(activity, size, dark)
    # Validate the complete calendar and finish all rendering before writing.
    for path, content in outputs.items():
        if not path.exists() or path.read_text() != content:
            path.write_text(content)


if __name__ == "__main__":
    main()
