#!/usr/bin/env python3
"""Fetch real contribution metrics from the GitHub GraphQL API.

Prints GitHub Actions outputs (key=value) for:
  commits  -> commit contributions in the last 7 days, e.g. "+12 / wk"
  streak   -> consecutive days with contributions, e.g. "5 days"
  year     -> total contributions in the last year, e.g. "1,240"

Falls back to "—" for every field if the API call fails, so the ticket
never shows made-up numbers.
"""
import datetime as dt
import json
import os
import sys
import urllib.request

QUERY = """
query($login: String!, $weekFrom: DateTime!, $now: DateTime!) {
  user(login: $login) {
    week: contributionsCollection(from: $weekFrom, to: $now) {
      totalCommitContributions
    }
    year: contributionsCollection {
      contributionCalendar {
        totalContributions
        weeks { contributionDays { date contributionCount } }
      }
    }
  }
}
"""


def fetch(login: str, token: str) -> dict:
    now = dt.datetime.now(dt.timezone.utc)
    variables = {
        "login": login,
        "weekFrom": (now - dt.timedelta(days=7)).isoformat(),
        "now": now.isoformat(),
    }
    req = urllib.request.Request(
        "https://api.github.com/graphql",
        data=json.dumps({"query": QUERY, "variables": variables}).encode(),
        headers={"Authorization": f"bearer {token}", "Content-Type": "application/json"},
    )
    with urllib.request.urlopen(req, timeout=30) as resp:
        payload = json.load(resp)
    if payload.get("errors"):
        raise RuntimeError(payload["errors"])
    return payload["data"]["user"]


def current_streak(days: list) -> int:
    days = sorted(days, key=lambda d: d["date"])
    today = dt.datetime.now(dt.timezone.utc).date().isoformat()
    # Today may still be empty when the job runs; don't break the streak for it.
    if days and days[-1]["date"] == today and days[-1]["contributionCount"] == 0:
        days = days[:-1]
    streak = 0
    for day in reversed(days):
        if day["contributionCount"] == 0:
            break
        streak += 1
    return streak


def main() -> None:
    login = os.environ.get("GH_LOGIN", "GabrielBaiano")
    token = os.environ.get("GH_TOKEN", "")
    out = {"commits": "—", "streak": "—", "year": "—"}
    try:
        user = fetch(login, token)
        cal = user["year"]["contributionCalendar"]
        days = [d for w in cal["weeks"] for d in w["contributionDays"]]
        streak = current_streak(days)
        out["commits"] = f"+{user['week']['totalCommitContributions']} / wk"
        out["streak"] = f"{streak} day" if streak == 1 else f"{streak} days"
        out["year"] = f"{cal['totalContributions']:,}"
    except Exception as exc:  # keep the job alive, just don't invent numbers
        print(f"warning: could not fetch stats: {exc}", file=sys.stderr)
    for key, value in out.items():
        print(f"{key}={value}")


if __name__ == "__main__":
    main()
