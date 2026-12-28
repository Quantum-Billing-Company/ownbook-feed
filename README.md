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
