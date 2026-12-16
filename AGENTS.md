# agents.md

Hugo static site → GitHub Pages. No theme: every template is in `layouts/` (it began as `hugo-bearblog`, removed Oct 2026).

## Structure

```
hugo.toml          # site config, permalinks, build settings
content/           # markdown content (blog/, _index.md, now.md)
layouts/           # template overrides (_default/, partials/)
archetypes/        # front matter for `hugo new content/blog/…`
static/            # images, files
assets/            # social card background and fonts (og/, fonts/), diagrams/
public/            # build output (git-ignored)
data/tags.json     # tag vocabulary (with descriptions), shared by Writing and Notes
data/projects.toml # the Projects page, by theme
scripts/           # check-til.py, check-tokens.py, diagrams.py (CI + pre-commit)
```

## Commands

```bash
hugo server -D --openBrowser   # dev server (drafts enabled)
hugo --minify                  # production build
hugo new content/blog/post.md  # new post
```

## Blog Post Front Matter (TOML)

```toml
title = ""
date = "YYYY-MM-DD"
description = ""
tags = []
draft = false  # optional
```

## URLs

- Home `/` is the Writing index (`content/_index.md`, `layouts/_default/writing.html`); `/articles/` and `/blog/` redirect to it. About is `/about/` (`content/about.md`).
- Visiting card: `/hello/` (`content/hello.md`, `layouts/_default/hello.html`, styles under "Hello" in `style.html`); `/card/` and `/me/` redirect to it. Not in the nav. A page of its own: no site header or footer (it does not use `baseof.html`). Its link preview is `static/images/hello-og.png`, a 1200×630 picture of the card front; remake it when the front changes. From 1080px wide, both sides of the card show side by side and nothing turns. The share button (and `/hello/#qr`) opens a large QR code for the page, with the link to send or copy. The Save contact button downloads `static/saurabh-kumar.vcf` (name, role, email, WhatsApp link, city); keep it in step with the card. No phone number on the site: WhatsApp uses the contact-QR link (`wa.me/qr/…`), which hides the number.
- Posts: `/articles/YYYY/MM/slug/`
- Tags: `/tags/<tag>/`, index `/tags/`. One `tags` taxonomy covers Writing posts and notes; use names from `data/tags.json`. Old tag URLs (`/articles/<tag>/`, `/til/tags/<tag>.html`) are redirects published by `layouts/partials/tags/legacy-redirects.html`
- Notes: `/til/<unix-ts>/`. Week pages: `/til/weekly/YYYY-MM-DD.html` (for the feed; old toots link to `#anchor` there). Source pages: `/til/from/<domain>/`, index `/til/from/`. Type pages: `/til/type/<id>/`, index `/til/type/`.

## Notes (formerly TIL)

The section is called "Notes" everywhere a reader sees it (nav, page title, eyebrows, feed title, `llms.txt`, social cards). Its folder (`content/til/`), Hugo section (`til`), layouts (`layouts/til/`, `partials/til/`), URLs (`/til/…`, `/til/rss.xml`) and `scripts/check-til.py` keep the old name. Don't move them.

One file per note: `content/til/<unix-ts>.md`, published at `/til/<unix-ts>/`. The timestamp is the permanent ID.

```toml
+++
title = "EmbeddingGemma 2"           # the title; safe to change (a link note shows its heading instead)
date = 2026-10-19T12:00:00Z          # UTC; must match the filename's timestamp
tags = ["ai", "rag"]                 # from data/tags.json
kind = "tool"                        # note type: tool, idea or observation (link notes set none)
mastodon = "117465622405124446"      # optional: status ID of a hand-made post; shows a "Discuss" link
anchor = "embeddinggemma-2"          # migrated notes only: keeps old week-page links
+++
Markdown body.
```

- Link notes point at one source and usually quote it (after Jim Nielsen's notes and Chris Coyier's links). Add a `[source]` table after the other keys. The body is free Markdown: an optional intro line, one or more `>` blockquotes (word for word), and any comment of your own. A link note with no comment is fine: a body of only a blockquote.

  ```toml
  [source]
  url = "https://www.wired.com/story/…"          # the exact source; its domain is shown and grouped
  author = "Steven Levy"                          # who wrote or said it
  title = "‘Just Ridiculous’: A Famed Philosopher Takes on AI Consciousness"  # optional, one line: the source's title
  context = "interviewing Thomas Nagel"           # optional, one line (Markdown)
  ```

  The note is titled with the source, linked to `url` with a ↗ arrow: `title` from `[source]`, else "<author> on <site>" (`partials/til/site-name.html` maps known domains to names, such as `x.com` to "X"; other domains are used as is). Under it, the source line: author (left out when the heading already names them), context, domain. The domain shows only there: with 2 or more notes from the site it links to the source page and carries the count as a small chip; with 1 it is plain text. The date links to the note's page. That heading is the link note's title everywhere: HTML title, Open Graph, Twitter and schema.org tags, social card, archive, pagers, feeds, `llms.txt`, Markdown copy. `layouts/partials/page-title.html` is the one place that picks it; use it, not `.Title`, wherever a note's title is shown. A link note's front matter `title` is only a fallback (`check-til.py` still requires it); set it to the heading so the file matches the site. `layouts/partials/seo/` holds copies of Hugo's embedded Open Graph, Twitter and schema.org templates, changed only to take the title from that partial; refresh them when Hugo is upgraded. `[quote]`, the old one-quote format, is gone: `check-til.py` rejects it.
- Note types (`data/note-types.toml`: id, name, description, color token): Link, Tool, Idea, Observation. The front matter key is `kind`, not `type`: Hugo reserves `type` to pick a layout, and a note with `type = "tool"` loses the note page layout. A note with `[source]` is always "link" and sets no `kind`; every other note must set `kind` to tool, idea or observation. `partials/til/kind.html` is the one place that applies this rule (templates pass `.Params`, the adapters a front matter map). The label (`partials/til/kind-label.html`) is a small square in the type's `--type-*` color plus the name in muted uppercase mono, linked to `/til/type/<id>/`. It sits in the left margin above the date (on phones, one row above the title: label left, date right), as the note page's eyebrow (in place of "Notes", which the site nav already shows), as "<Type> note" in the Markdown copy header and at the top of each feed item, and as `<category>` in tag feeds.
- Type pages: `content/til/type/_content.gotmpl` makes `/til/type/<id>/` for each type with notes (layout `til/til-kind.html`, `params.kind`, `params.notes`); `/til/type/` lists the types with counts (`til/til-kinds.html`). It and the source-page adapter read notes through `partials/til/note-index.html`.
- Dates: `partials/til/date.html` wraps the absolute date in GitHub's `relative-time` element ("3 days ago" up to 30 days, then "Dec 8, 2026"; the tooltip shows the full date and time). Without JS the absolute date stays. The script is `assets/js/vendor/relative-time-element-5.5.0.js` (MIT, licence beside it), loaded by `custom_body.html` on Notes, tag and series pages. Feeds, Markdown copies and `llms.txt` keep absolute dates. To upgrade, replace the file with the package's `dist/bundle.js` and change the version in the name and in `custom_body.html`.
- Every note in a list has three zones (`partials/til/note.html`): type label and date in the margin; title, source line and body in the middle; a foot row with tags, then "Discuss ↗" (the Mastodon thread; `partials/til/discuss-link.html`). No foot row when a note has neither.
- A link note's page ends with "More from this source" (`partials/til/more-from.html`): up to 5 other notes from the domain, then "All N notes" when there are more.
- Domain: the url's host, lower case, without `www.` (`partials/til/domain.html`; the only place that computes it). `partials/til/source.html` gathers a link note's source for templates; `source-title.html` and `source-line.html` draw it.
- Source pages: `content/til/from/_content.gotmpl` reads note front matter (through `partials/til/note-index.html`) and makes `/til/from/<domain>/` for each domain (drafts and future-dated notes do not count) (layout `til/til-source.html`, `params.notes` = note IDs, newest first). `/til/from/` lists the domains (`til/til-sources.html`). Restart `hugo server` after you add a link note to a new domain: the adapter does not rerun on note edits.
- `partials/quote.html` now serves only the quote shortcode in posts: `{{< quote author="…" url="…" context="…" >}}text{{< /quote >}}` (`layouts/shortcodes/quote.html`, and `quote.markdown.md` for the Markdown copy).
- Feeds: `partials/til/feed-body.html` gives a note's feed HTML; for a link note it puts the source title and source line first. `single.markdown.md` adds a `Link: [title](url) (domain), by author, context` line to a link note's Markdown copy.
- Reader navigation (eyebrow row): Latest `/til/` (full notes, 10 per page) · Archive `/til/archive/` (titles by year) · Tags `/tags/` · Series `/series/`. The stream link is "Latest" so that it does not repeat the nav's "Notes".
- `layouts/til/single.html` renders a note; `til-home.html` the stream; `til-archive.html` the archive; `til-home.tilrss.xml` the feed at `/til/rss.xml` (one item per week).
- `content/til/weekly/_content.gotmpl` creates a page per week from note filenames, for the feed and old toot links (not in the nav; `/til/weekly/` forwards to the archive). A week ends on the Sunday after the note's date (UTC); the adapter is the only place that computes this and gives each week page `params.notes`. `partials/til/page-notes.html` turns a week or source page's `params.notes` into pages.
- Retired URLs redirect through `aliases` in the front matter of the page they now point to (notes, posts, `content/tags/<tag>/_index.md`). Don't add static redirect stubs.
- Newer/older links use `layouts/partials/pager.html` everywhere: newer on the left, older on the right.
- `scripts/check-til.py` enforces the rules above (date = filename, known keys and tags, a link note's `[source]`, a known `kind` on every other note). CI runs it before the build; so does the local pre-commit hook.
- Add notes with cowork-kb's `scripts/til_add.py` (the `/til` skill), or by hand with a fresh timestamp. For a link note, pass `--source-url`, `--source-author` and optionally `--source-title` and `--source-context`; it writes `[source]` and takes the body (with its `>` quotes) as given.

## Diagrams

Explanatory figures in posts and notes, and social-card cover art. Draw them with the `diagram` skill (`.agents/skills/diagram/SKILL.md`); it holds the grammar. Files: `assets/diagrams/<content file name>/<name>.svg`, placed with the `diagram` shortcode and colored by the `.diagram` rules in `style.html`. `scripts/diagrams.py` checks them (CI and pre-commit), previews them, and renders `cover.svg` to the committed `cover.png`.

## Social cards

Each post and note gets its own 1200×630 card at `<page URL>og.png`, drawn by Hugo at build time. `layouts/partials/og/card.html` draws the eyebrow ("Writing" or "Notes" and the date), title and tags on `assets/og/background.png`. `layouts/partials/_funcs/get-page-images.html` (a copy of Hugo's embedded one, plus one block) feeds the card to Hugo's OG and Twitter templates. Other pages use `static/images/og.png`. When `assets/diagrams/<content file name>/cover.png` exists, the card puts it right of a narrower title. To use a hand-made image, set `images = ["/images/x.png"]` in front matter.

## Markdown copies and llms.txt

Every regular page (posts, notes, About, Now, Projects) also renders `<page URL>index.md`: output format `markdown` in `hugo.toml`, template `layouts/_default/single.markdown.md`. The copy is the page's source with shortcodes rendered and site-relative links made absolute, under a short header.

- `custom_head.html` links it with `rel="alternate" type="text/markdown"`.
- `layouts/partials/page-markdown.html` draws the "Markdown Copy · View" row on posts, notes and prose pages. The Copy script is in `custom_body.html`.
- `/llms.txt` (`layouts/index.llms.txt`, output format `llms`) lists About, Projects, Now, every post and every note, pointing at the Markdown copies.
- Week and source pages set `outputs` to HTML only in their content adapters.

## Projects page

`content/projects.md` holds only the title, lede and intro. The projects live in `data/projects.toml`, grouped by theme; `layouts/_default/projects.html` renders them and `layouts/partials/projects-markdown.md` writes the same list into `/projects/index.md`.

- Themes, and the projects inside each theme, render in file order. Put ongoing work first.
- Each project: `one` (what it is), optional `short` (about 12 words, shown muted), `role`, optional `outcome` (shown in the accent).
- `detail` keeps the long story. The page does not show it; it is there for project pages later. Update it when a project changes.

## Naming

- **Writing**: long posts. Section `content/blog/`, URLs `/articles/…`, eyebrow "Writing". Say "post".
- **Notes** (formerly TIL): short notes. Section `content/til/`, URLs `/til/…`, page title and nav label "Notes", eyebrow "Notes". Say "note". A note with `[source]` is a "link note".
- **Tags**: shared by both, at `/tags/`.

## Deploy

Push to `main` → GitHub Actions (`hugo-deploy.yml`) → `scripts/check-til.py` → `scripts/check-tokens.py` → `scripts/diagrams.py check` → `hugo --minify` (Hugo pinned to 0.172.0) → GitHub Pages.

Nothing posts to social media automatically. Saurabh posts by hand (X, Mastodon, LinkedIn). To link a note to its Mastodon thread, set `mastodon` to the status ID in the note's front matter.

## Notes

- Custom styles: `layouts/partials/style.html`. Sizes, colors, line heights and tracking come from the tokens in its `:root`; `docs/brand/design-tokens.md` documents them and its rules (serif for display only, one body style). `scripts/check-tokens.py` (CI and pre-commit) fails when the two disagree or a component sets a literal font size.
- Syntax highlighting: `syntax-dark.css`, `syntax-light.css`
- `.pi/design/` is a copy of the tokens for Pi Pocket's Design canvas (DTCG tokens, a dark mode, component specimens). `style.html` stays the source of truth: when a token changes there, update it with Pi Pocket's `design_system` tool too. `dist/` is generated and git-ignored.
