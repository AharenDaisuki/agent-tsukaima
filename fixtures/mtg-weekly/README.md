# MTGWeekly fixture

Offline sample for testing the contracts. To see the result, preview or render it yourself:

```bash
uv run tsukaima preview --fixture fixtures/mtg-weekly/episodes/sample/timeline.json
uv run tsukaima render --fixture fixtures/mtg-weekly/episodes/sample/timeline.json
```

The media is not part of this repository. Keep it in a directory beside your checkout and link it in:

```bash
ln -s ../../mtg-weekly assets/mtg-weekly
```

That directory holds the card images under `shared/` and the audio in `episodes/sample/test-tone.m4a`. Each image must sit at the `path` given in `timeline.json`. `uv run pytest` checks only the contracts. Pruning may remove images from `shared/`, so restore any missing image before rendering.

The numbers in `analysis.json` are made up for testing. They do not describe real tournament results. The 40-second sample covers only the Meta Share and Silver Bullet segments.

## Card images

| Card | Printing | Artist | Source |
| --- | --- | --- | --- |
| Snakeskin Veil | TDM 159 | Monztre | [Scryfall](https://scryfall.com/card/tdm/159/snakeskin-veil) |
| Monastery Swiftspear | BRO 144 | Gabor Szikszai | [Scryfall](https://scryfall.com/card/bro/144/monastery-swiftspear) |

The card images are © Wizards of the Coast LLC and are not covered by this project's GPL-3.0 license.

## Audio

`test-tone.m4a` is a synthesized 40-second test track generated with FFmpeg.
