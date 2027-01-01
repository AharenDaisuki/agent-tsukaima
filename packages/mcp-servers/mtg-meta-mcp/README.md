# MTG Meta MCP

stdio server for weekly online Magic tournament statistics. It reads two sources and computes each one separately:

- [Videre Project API](https://videreproject.com/api-reference) (`https://api.videreproject.com/`)
- [mtg-meta-analyzer](https://github.com/j6e/mtg-meta-analyzer) public JSON under `data/<format>/`

Event coverage:

- Videre kinds used in weekly statistics: `Challenge`, `League`, `Qualifier`, `Showcase`, `Championship`
- Videre kinds left out: `Preliminary`, `Premier`, `Daily`
- Analyzer caches every in-window event JSON, including paper events
- Analyzer weekly statistics use online events only; paper events stay in the cache for later use

## Tools

Every tool takes `format` (default `Standard`), `days` (default 7), optional `source` (`videre` or `analyzer`), and optional `end` (`YYYY-MM-DD`).

- `get_weekly_metagame_share` returns shares, player counts, and week-over-week deltas.
- `get_archetype_winrate_matrix` returns overall win rates and matchups. Byes and intentional draws are excluded. Mirror matches are marked separately.
- `get_top8_decks` returns ranked finishes from events that publish standings.
- `get_deck_iteration` returns Winrate Splitter and Card Impact for the main archetypes.
- `get_pickup_decklists` returns low-share decks that still posted a high finish.
- `get_breakout_cards` returns cards whose play rate rose versus the previous window.

Percentages use a 0-100 scale. League samples publish only some decklists, so shares lean toward high-win records.

## Algorithm sources

Winrate Splitter and Card Impact are computed in this repository. The analyzer site calculates them in the browser and does not publish a statistics API. The Python modules are rewrites of the MIT-licensed TypeScript sources:

- [winrate-calculator.ts](https://github.com/j6e/mtg-meta-analyzer/blob/master/src/lib/utils/winrate-calculator.ts)
- [winrate-splitter.ts](https://github.com/j6e/mtg-meta-analyzer/blob/master/src/lib/utils/winrate-splitter.ts)
- [statistical-splitter.ts](https://github.com/j6e/mtg-meta-analyzer/blob/master/src/lib/utils/statistical-splitter.ts)
- [card-impact.ts](https://github.com/j6e/mtg-meta-analyzer/blob/master/src/lib/utils/card-impact.ts)
- [logistic-regression.ts](https://github.com/j6e/mtg-meta-analyzer/blob/master/src/lib/algorithms/logistic-regression.ts)
- [statistics.ts](https://github.com/j6e/mtg-meta-analyzer/blob/master/src/lib/algorithms/statistics.ts)
- [linalg.ts](https://github.com/j6e/mtg-meta-analyzer/blob/master/src/lib/algorithms/linalg.ts)
- [archetype-classifier.ts](https://github.com/j6e/mtg-meta-analyzer/blob/master/src/lib/algorithms/archetype-classifier.ts)
- [data/archetypes/standard.yaml](https://github.com/j6e/mtg-meta-analyzer/blob/master/data/archetypes/standard.yaml)

Method notes: [https://j6e.me/mtg-meta-analyzer/methods](https://j6e.me/mtg-meta-analyzer/methods). Column definitions: [https://j6e.me/mtg-meta-analyzer/archetypes](https://j6e.me/mtg-meta-analyzer/archetypes). License: [MIT](https://github.com/j6e/mtg-meta-analyzer/blob/master/LICENSE) for code, CC BY 4.0 for the analysis notes.

## Config

`TSUKAIMA_MCP_CONFIG` must include `topic_id`. `format` and `episode_id` are optional. `TSUKAIMA_ASSETS_DIR` selects the asset root. Downloaded JSON and YAML stay outside the repository. A successful network request refreshes the same cache key. If the network request fails, the server reads that key. A missing cache key is an error.
