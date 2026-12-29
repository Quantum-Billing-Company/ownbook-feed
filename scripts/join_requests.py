#!/usr/bin/env python3
"""Turn checked join/leave requests from Ownbook sites into pull requests on feeds.json.

Ownbook sites never hold a key to this repository. A site asks the directory hub (an
Ownbook site, faceprintlab.com) to join or leave the Reader list; the hub checks that the
request comes from the site itself and that the site has an Ownbook feed, and lists it at
<hub>/api/directory/requests. This script (run by .github/workflows/join-requests.yml)
reads that list, checks each site's feed again, and opens one pull request per site.
Nothing changes in feeds.json until the repository owner merges the pull request.

Usage: python3 scripts/join_requests.py --hub https://faceprintlab.com [--dry-run]
Needs git and the GitHub CLI (gh) with GH_TOKEN set, unless --dry-run.
"""

import argparse
import datetime as dt
import json
import os
import re
import subprocess
import sys
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET

FEEDS = "feeds.json"
MAX_PER_RUN = 10
REJECTED_DAYS = 30
UA = "ownbook-feed join requests (+https://github.com/Quantum-Billing-Company/ownbook-feed)"


def fetch(url, limit=3_000_000):
    req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept": "application/json, application/rss+xml, */*;q=0.5"})
    with urllib.request.urlopen(req, timeout=30) as res:
        if res.status != 200:
            raise ValueError(f"{url} answered {res.status}")
        body = res.read(limit + 1)
        if len(body) > limit:
            raise ValueError(f"{url} is too large")
        return body


def normalize_site(url, allow_http=False):
    p = urllib.parse.urlsplit(str(url).strip())
    schemes = ("https", "http") if allow_http else ("https",)
    if p.scheme not in schemes or not p.hostname or p.username or p.password or p.query or p.fragment:
        return None
    path = p.path.rstrip("/")
    if path and not re.fullmatch(r"(/[A-Za-z0-9._\-~]+)+", path):
        return None
    port = f":{p.port}" if p.port else ""
    return f"{p.scheme}://{p.hostname.lower()}{port}{path}"


def clean(text, limit):
    text = re.sub(r"<[^>]*>", " ", text or "")
    text = "".join(" " if (ord(c) < 32 or 0x7F <= ord(c) < 0xA0 or c in "\u200b\u200e\u200f\u202a\u202b\u202c\u202d\u202e\u2066\u2067\u2068\u2069") else c for c in text)
    return re.sub(r"\s+", " ", text).strip()[:limit].strip()


def read_ownbook_feed(url):
    root = ET.fromstring(fetch(url))
    channel = root.find("channel")
    if root.tag != "rss" or channel is None or (channel.findtext("generator") or "").strip() != "Ownbook":
        raise ValueError("not an Ownbook RSS feed")
    title = clean(channel.findtext("title"), 80)
    if not title:
        raise ValueError("the feed has no title")
    return title, clean(channel.findtext("description"), 200)


def slug(site):
    p = urllib.parse.urlsplit(site)
    return re.sub(r"[^a-z0-9.-]+", "-", (p.hostname + (f"-{p.port}" if p.port else "") + p.path).lower()).strip("-")[:80]


def run(*cmd, check=True):
    return subprocess.run(cmd, check=check, capture_output=True, text=True)


def check_list(data, allow_http=False):
    """The same checks as check.yml (pull requests opened by this workflow do not run it)."""
    feeds = data.get("feeds")
    urls = [f.get("url", "") for f in feeds]
    assert data.get("version") == 1 and isinstance(feeds, list) and feeds, "feeds.json must have version 1 and feeds"
    assert all(u.startswith("https://") or (allow_http and u.startswith("http://")) for u in urls), "every feed url must be https"
    assert len(urls) == len(set(urls)), "feed urls must be unique"


def earlier_prs(host, branch_prefix):
    """Pull requests opened earlier for this site and action."""
    out = run("gh", "pr", "list", "--state", "all", "--limit", "50", "--search", f'"{host}" in:title',
              "--json", "number,state,closedAt,mergedAt,headRefName").stdout
    return [p for p in json.loads(out or "[]") if p["headRefName"].startswith(branch_prefix)]


def handle(r, args, current, listed, repo, now, report):
    """Open a pull request for one request. Returns 1 when one was opened (or tried)."""
    action = r.get("action")
    site = normalize_site(r.get("site", ""), args.allow_http)
    if action not in ("join", "leave") or not site:
        report.append(f"Skipped a request with an unusable address or action: {str(r.get('site'))[:100]!r}")
        return 0
    feed = site + "/feed"
    host = urllib.parse.urlsplit(site).hostname
    in_list = feed.lower() in listed
    if (action == "join" and in_list) or (action == "leave" and not in_list):
        report.append(f"{site}: nothing to do ({'already listed' if in_list else 'not listed'}).")
        return 0

    branch_prefix = f"{action}/{slug(site)}"
    if not args.dry_run:
        earlier = earlier_prs(host, branch_prefix)
        if any(p["state"] == "OPEN" for p in earlier):
            report.append(f"{site}: a pull request is already open.")
            return 0
        recent_no = [p for p in earlier if p["state"] == "CLOSED" and not p.get("mergedAt") and p.get("closedAt")
                     and now - dt.datetime.fromisoformat(p["closedAt"].replace("Z", "+00:00")) < dt.timedelta(days=REJECTED_DAYS)]
        if recent_no:
            report.append(f"{site}: turned down in the last {REJECTED_DAYS} days (#{recent_no[0]['number']}), skipped.")
            return 0

    data = json.loads(json.dumps(current))
    if action == "join":
        try:
            title, description = read_ownbook_feed(feed)
        except Exception as e:  # noqa: BLE001 - any failure means "not listed this time"
            report.append(f"{site}: feed check failed ({str(e)[:120]}), skipped.")
            return 0
        entry = {"url": feed, "site": site, "title": title}
        if description:
            entry["description"] = description
        data["feeds"].append(entry)
        pr_title = f"Add {host} to the Reader list"
    else:
        title, description = clean(r.get("title"), 80), ""
        data["feeds"] = [f for f in data["feeds"] if f["url"].rstrip("/").lower() != feed.lower()]
        pr_title = f"Remove {host} from the Reader list"
    data["updated"] = now.date().isoformat()
    check_list(data, args.allow_http)

    requested = clean(r.get("requested_at"), 40)
    details = json.dumps({"url": feed, "site": site, "title": title, "description": description,
                          "ownbook_version": clean(r.get("version"), 30), "requested_at": requested},
                         ensure_ascii=False, indent=2).replace("```", "'''")
    body = (
        f"{'An Ownbook site asked to be listed in the Ownbook Reader app.' if action == 'join' else 'An Ownbook site asked to be taken off the Ownbook Reader list.'}\n\n"
        "The directory hub confirmed that the request came from the site itself (a one-time proof on the site) "
        f"and this workflow read the site's Ownbook feed again just now. Text below comes from the site, not from us:\n\n"
        f"```json\n{details}\n```\n\n"
        f"- Open the site before you decide: {site}\n"
        f"- **Merge** to {'list it' if action == 'join' else 'take it off the list'}. The app reads the list again within a day.\n"
        f"- **Close** to turn it down. The same request is not opened again for {REJECTED_DAYS} days.\n"
    )

    if args.dry_run:
        report.append(f"{site}: would open \"{pr_title}\"\n{json.dumps(data['feeds'][-1] if action == 'join' else {'removed': feed}, ensure_ascii=False)}")
        return 0

    branch = f"{branch_prefix}-{now:%Y%m%d%H%M}"
    run("git", "checkout", "-q", "-B", branch, "origin/main")
    with open(FEEDS, "w", encoding="utf-8") as fh:
        json.dump(data, fh, ensure_ascii=False, indent=2)
        fh.write("\n")
    run("git", "add", FEEDS)
    run("git", "commit", "-q", "-m", pr_title)
    run("git", "push", "-q", "origin", branch)
    run("git", "checkout", "-q", "main")
    pr = run("gh", "pr", "create", "--base", "main", "--head", branch, "--title", pr_title, "--body", body, check=False)
    if pr.returncode == 0:
        report.append(f"{site}: opened {pr.stdout.strip()}")
    else:
        # Organizations can stop workflows from opening pull requests; fall back to an issue.
        compare = f"https://github.com/{repo}/compare/main...{urllib.parse.quote(branch, safe='/')}?expand=1"
        issue = run("gh", "issue", "create", "--title", pr_title,
                    "--body", body + f"\nThis workflow may not open pull requests in this repository, so the change is on branch `{branch}`. "
                    f"Open it as a pull request here: {compare}\n", check=False)
        report.append(f"{site}: could not open a pull request ({pr.stderr.strip()[:200]}); "
                      + (f"opened issue {issue.stdout.strip()}" if issue.returncode == 0 else f"issue failed too ({issue.stderr.strip()[:200]})"))
    return 1


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--hub", required=True)
    ap.add_argument("--dry-run", action="store_true", help="print what would happen, change nothing")
    ap.add_argument("--allow-http", action="store_true", help="local tests only")
    args = ap.parse_args()

    hub = args.hub.rstrip("/")
    payload = json.loads(fetch(f"{hub}/api/directory/requests"))
    requests = payload.get("requests") or []
    print(f"{len(requests)} request(s) at {hub}")

    with open(FEEDS, encoding="utf-8") as fh:
        current = json.load(fh)
    listed = {f["url"].rstrip("/").lower() for f in current["feeds"]}
    repo = os.environ.get("GITHUB_REPOSITORY", "Quantum-Billing-Company/ownbook-feed")
    now = dt.datetime.now(dt.timezone.utc)
    report, opened = [], 0

    for r in requests:
        try:
            opened += handle(r, args, current, listed, repo, now, report)
        except Exception as e:  # noqa: BLE001 - one bad request must not stop the others
            report.append(f"{str(r.get('site'))[:100]!r}: failed ({str(e)[:200]})")
            run("git", "checkout", "-q", "-f", "main", check=False)
        if opened >= MAX_PER_RUN:
            report.append("Stopped: the rest wait for the next run.")
            break

    text = "\n".join(report) or "No requests."
    print(text)
    summary = os.environ.get("GITHUB_STEP_SUMMARY")
    if summary:
        with open(summary, "a", encoding="utf-8") as fh:
            fh.write("## Join requests\n\n" + "\n".join(f"- {line}" for line in text.splitlines()) + "\n")


if __name__ == "__main__":
    sys.exit(main())
