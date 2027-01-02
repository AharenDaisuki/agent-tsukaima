# MTGWeekly fixture

Offline sample for testing the contracts. From a fresh clone, install dependencies as described in the [README](../../README.md), then prepare the media and render:

```bash
mkdir -p ../mtg-weekly/shared ../mtg-weekly/episodes/sample
ln -s ../../mtg-weekly assets/mtg-weekly
uv run python fixtures/mtg-weekly/prepare.py
uv run tsukaima preview --fixture fixtures/mtg-weekly/episodes/sample/timeline.json
uv run tsukaima render --fixture fixtures/mtg-weekly/episodes/sample/timeline.json
```

The media is not part of this repository. Keep it in a directory beside your checkout and link it in as shown above.

`prepare.py` starts the topic's Scryfall MCP server, looks up the two sample cards by name, caches each full-card `png`, and writes `episodes/sample/test-tone.m4a` with FFmpeg. Each image must sit at the `path` given in `timeline.json`. A second run of the same card and format hits the cache and does not download again. `uv run pytest` checks only the contracts. Pruning may remove images from `shared/`, so restore any missing image before rendering.

To hear real narration instead of the test tone:

```bash
uv run tsukaima speak --fixture fixtures/mtg-weekly/episodes/sample/timeline.json
uv run tsukaima render --fixture outputs/mtg-weekly/sample/06-timeline.aligned.json
```

The numbers in `analysis.json` are made up for testing. They do not describe real tournament results. `deck_iteration` now stores Winrate Splitter and Card Impact signals, not added/removed card lists. Live weekly statistics come from Videre and mtg-meta-analyzer and are cached outside the repository; fixtures stay the sample path. The 40-second sample covers only the Meta Share and Silver Bullet segments. `episodes/spoken/` lengthens one narration so alignment can be checked.

`tsukaima plan --topic mtg-weekly --week 2027-W01 --from-snapshot <snapshot.json>` writes analysis, script, and Timeline under `outputs/mtg-weekly/<week>/`.

## Card images

| Card | Printing | Artist | Source |
| --- | --- | --- | --- |
| Snakeskin Veil | TDM 159 | Monztre | [Scryfall](https://scryfall.com/card/tdm/159/snakeskin-veil) |
| Monastery Swiftspear | BRO 144 | Gabor Szikszai | [Scryfall](https://scryfall.com/card/bro/144/monastery-swiftspear) |

The card images are © Wizards of the Coast LLC and are not covered by this project's GPL-3.0 license.

## Audio

`test-tone.m4a` is a synthesized 40-second test track generated with FFmpeg. After `tsukaima speak`, narration audio lives under `episodes/<episode>/speech/`.
