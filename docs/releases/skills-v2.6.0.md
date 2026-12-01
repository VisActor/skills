# VisActor Skills 2.6.0

## New capabilities

- `self-media-note-maker` creates image posts for outfits, travel, food, and
  personal reflections. It can deliver a draft with post copy and a page
  storyboard, or turn an approved draft into editable HTML and PNGs. Four
  [showcase examples](https://github.com/VisActor/skills/tree/skills-v2.6.0/examples/self-media-note-maker)
  illustrate the different formats.
- `creative-data-storytelling` adds four examples for relationships between
  individual records. They track matched respondents across categories, place an
  exceptional value in its distribution, gather known shared members, and show
  the minimum possible overlap when only group totals are known. The catalog and
  design guide explain the data each example needs.
- This release packages the Chart Assistant changes already available on
  `main`. They include guidance and examples for horizontal rankings,
  side-by-side plots, Sankey colors, inline titles, and point annotations.

## Fixes

- The note maker validates PNG data before rendering travel previews and uses
  browser-generated image URLs for the preview and zoom views.
- Chart Assistant uses validation and readbacks for chart edits, with clearer
  requirements for editable cards and PNG delivery.

## Breaking changes and migration

None. Install the new Skill with
`npx skills add VisActor/skills --skill self-media-note-maker` or download
`self-media-note-maker.zip` for manual import. Use fresh output paths when
rerunning an export or a recipe build to preserve existing drafts.

## Known limitations

- The note maker uses Python 3.10+, Playwright, Pillow, and a compatible browser.
  Fonts can load from pinned CDN sources or from optional licensed local files.
- The note maker retains its separate `LicenseRef-Proprietary` notice and
  third-party font notices. Consult the included `LICENSE.txt` for its terms.
