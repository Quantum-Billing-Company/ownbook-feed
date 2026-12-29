# ownbook-feed

The list of Ownbook sites that the **Ownbook Reader** app shows when it is opened for the
first time. The app downloads it from:

```
https://raw.githubusercontent.com/Quantum-Billing-Company/ownbook-feed/main/feeds.json
```

App code: Quantum-Billing-Company/ownbook-app. Site code: Quantum-Billing-Company/ownbook.

## feeds.json

```json
{
  "version": 1,
  "updated": "2026-12-28",
  "feeds": [
    { "url": "https://faceprintlab.com/feed", "site": "https://faceprintlab.com",
      "title": "Face Print Lab", "description": "..." }
  ]
}
```

- `url` (required): the site's RSS feed. For an Ownbook site this is `https://<site>/feed`.
- `site`, `title`, `description` (optional): shown before the feed is first read. The app
  takes the real title and picture from the feed itself.
- Any RSS 2.0 or Atom feed works, not only Ownbook sites.

## Adding or removing a site

Edit `feeds.json` and push to `main`. The app reads the list again once a day. A site
the user removed in the app stays removed; a site removed from this list stays in the
app for people who already have it, until they remove it themselves.

Keep the file valid JSON (CI checks it with `jq` and checks that every `url` is https).

## New sites ask to join

An Ownbook site can ask to be in this list: a box in the Ownbook installer (off by
default) or **Ask to join the list** in its dashboard. No site holds a key to this
repository. The request goes to the directory hub, faceprintlab.com, which:

1. fetches a one-time proof from the site itself (`/api/directory/proof/<token>`), so only
   the site, or its owner, can ask for it to be added or removed;
2. reads the site's `/feed` and checks it is an Ownbook feed;
3. lists the checked request at https://faceprintlab.com/api/directory/requests.

`.github/workflows/join-requests.yml` runs `scripts/join_requests.py` every 6 hours (and
on demand from the Actions tab). It reads that list, reads each feed again, and opens one
pull request per site ("Add example.com to the Reader list", or "Remove ..."), with the
site's title and description taken from its feed.

- **Merge** the pull request to list the site (or take it off). The app reads the list
  again within a day.
- **Close** it to turn the request down. The same request is not opened again for 30 days.

Pull requests that a workflow opens don't start other workflows, so the script runs the
same checks as `check.yml` itself before it pushes. If the organization doesn't let
workflows open pull requests (Organization settings, Actions, General, "Allow GitHub
Actions to create and approve pull requests"), the script opens an issue with a link that
makes the pull request in one click.

GitHub turns off scheduled workflows in a repository with no activity for 60 days; merging
a request or pressing "Run workflow" keeps it on.
