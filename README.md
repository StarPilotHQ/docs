# Starpilot Docs

Documentation for StarPilot, a standalone fork of openpilot.

## Local Development

Preview the docs website locally using:

1. Run `docker compose up --build`
2. Navigate to http://localhost:8000
3. When finished, `Ctrl+C` the docker command to stop the server.

## Channels and previews

The site has two channels, each built from its own branch:

- `main` publishes the stable docs at https://wiki.firestar.link/ and describes StarPilot's `stable`
  branch. The footer links to the same page in the testing docs.
- `testing` publishes https://wiki.firestar.link/testing/ and describes StarPilot's `testing` branch.
  Its pages carry a banner naming the StarPilot commit the last merged sync covered, with a link back
  to the same page on stable, and search engines are told not to index them.

Make changes that apply to Stable on `main`. Each publish run merges `main` into `testing`; when
that merge conflicts, it opens a `docs-backmerge` PR into `testing` to resolve by hand.

Every open PR from a branch in this repository gets a preview at
`https://wiki.firestar.link/preview/pr-<number>/`, plus a comment linking the preview and the pages
the PR changes. Previews rebuild on each push and are removed when the PR closes. PRs from forks get
no preview, because their workflow runs cannot write to GitHub Pages. Push the branch to this
repository instead if you need one.

`.github/workflows/publish.yml` rebuilds stable, testing and every preview on each run, then
force-pushes the result to `gh-pages`. It runs on pushes to `main` and `testing`, on PR updates,
and on `workflow_dispatch`. Pushes made with `GITHUB_TOKEN` trigger nothing, so automation that
pushes branches has to start it with `gh workflow run publish.yml`.

`mkdocs.yml` reads the channel from environment variables so it stays identical on both branches:
`DOCS_CHANNEL` (`stable`, `testing` or `preview`), `DOCS_SITE_URL`, `DOCS_BRANCH`,
`DOCS_PREVIEW_PR`, `DOCS_PREVIEW_BASE` and `DOCS_STARPILOT_SHA` (the commit shown in the testing
banner; `publish.yml` reads it from the newest `Docs-Sync-Range` trailer on the branch). To build the testing channel locally:

```bash
DOCS_CHANNEL=testing DOCS_SITE_URL=https://wiki.firestar.link/testing/ DOCS_BRANCH=testing mkdocs build
```

## Galaxy screenshots

Use collapsed `??? example "See this in Galaxy: …"` blocks near the relevant instructions.
Link each image to its full-size file, add descriptive alt text and a caption, and apply
the `.galaxy-screenshot` class with `loading="lazy"` and the image's width and height.
Keep the written instructions usable without opening an example.

The twelve images in `docs/assets/images/galaxy/` were captured on November 17–18, 2026 at a
390 × 844 portrait viewport, with the device parked and without changing its settings.
StarPort, navigation, controller mapping, tuning, and lane-centering examples use narrower
crops to focus on the relevant controls and exclude private or unrelated sections. Displayed settings
are examples, not recommendations. Interface labels can vary by version.

Before adding replacements, inspect every image for locations, routes, camera views,
API keys, network names, device identifiers, accounts and other personal information.
Exclude those regions or remove them completely; blur is not sufficient. Strip metadata,
review the final pixels, and keep unreviewed originals outside the repository and Git history.

## Search visibility

Every standalone guide should have a unique `title` and `description` in its Markdown
front matter. Describe the actual page content and keep device and vehicle claims in
sync with the project. Material uses these fields for search metadata and social cards.
The homepage also supplies `WebSite` structured data identifying StarPilot Docs.

Keep `docs/usage/galaxy.md` aligned with the detailed feature guides.

MkDocs generates `sitemap.xml` using `site_url`; `docs/robots.txt` advertises that sitemap.
Reusable files under `docs/hardware/embed/` are included in guides but excluded from
standalone output. Keep existing guide URLs stable when updating titles or navigation.

After deploying:

1. Verify the site in [Google Search Console](https://search.google.com/search-console)
   with an account that controls `wiki.firestar.link`.
2. Submit `https://wiki.firestar.link/sitemap.xml` and inspect the homepage,
   installation guide, and vehicle compatibility page. Request indexing for updated pages.
3. Track impressions, clicks, and indexed pages for StarPilot, StarPilot install,
   StarPilot comma 3/3X/4, Galaxy StarPilot, and vehicle-specific searches.
4. Keep links from the project GitHub README and official community pages pointing
   to this wiki and the relevant guides. Publish feature changes here alongside announcements
   so the documentation remains useful outside Discord.

Google chooses search titles and rankings; these changes do not guarantee a position.
See Google's guidance on [page titles](https://developers.google.com/search/docs/appearance/title-link),
[site names](https://developers.google.com/search/docs/appearance/site-names), and
[sitemaps](https://developers.google.com/search/docs/crawling-indexing/sitemaps/build-sitemap).

## Docs sync bot

`.github/workflows/docs-sync.yml` keeps the `testing` docs branch in step with StarPilot `testing`.
Every 4 hours it reads the StarPilot commits since the last synced commit, skips internal ones
(tests, CI, bots, vendored trees; see `.github/docs-sync/paths.yml`), and has an LLM edit the docs to
match the code. A code-grounded reviewer and a plain-language reader check the edits, then the bot
opens or updates one rolling PR into `testing`. Merging it advances the sync; closing it skips that
range. When StarPilot `stable` moves, the bot syncs up to that commit and opens a PR promoting the
`testing` docs into `main`.

The LLM is any OpenAI-compatible chat-completions endpoint with tool calling, configured like StarBot:

| Name | Kind | Example |
| --- | --- | --- |
| `OPENAI_ENDPOINT` | Actions variable | `https://openrouter.ai/api/v1` |
| `OPENAI_MODEL` | Actions variable | the provider's model id |
| `OPENAI_API_KEY` | Actions secret | |

The house style and prompts live in `.github/docs-sync/`. The bot's code and prompts always run from
`main`. Run the tests with `python -m pytest scripts/docs_sync`.

Comment on a bot PR (write access required):

- `/docs-bot revise <instructions>` reworks the PR with your instructions.
- `/docs-bot apply <H#> <option>` applies one of the suggested fixes listed under a Needs a human item.
- `/docs-bot answer <H#> <your answer>` resolves a Needs a human item with your own answer.
- `/docs-bot create-page <path>` writes a page the bot suggested and adds it to the navigation.
- `/docs-bot remove-page <path>` drops a page the bot added, with its navigation entry.
- `/docs-bot skip <docs/path.md>` drops the bot's edits to one existing page.

The bot may add up to two new pages per run when a feature has no home in the existing pages. Each
PR lists its commands, new pages, Needs a human items and suggested pages in the description.

Manual runs (Actions, docs-sync, Run workflow): `append` (default), `fresh` closes the open PR and
starts over, `dry_run` uploads the diff and PR body as an artifact without pushing. `base_sha` and
`target_sha` override the StarPilot range.

First-time setup:

1. `git push origin main:testing`
2. Run docs-sync with mode `split`. It opens a PR into `main` that removes text describing
   Testing-only behavior, with the evidence for each removal. Review and merge it.
3. Run docs-sync with mode `split_finalize`. It records the split on `testing` so the removals do not
   flow into it, and seeds the `docs-sync-state` branch. Scheduled runs start after this.
