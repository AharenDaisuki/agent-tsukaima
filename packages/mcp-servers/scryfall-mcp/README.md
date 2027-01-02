# Scryfall MCP

stdio server for looking up Magic cards and caching their images. Agents call structured tools. They do not write Scryfall query syntax.

## Tools

- `resolve_card(name, all_prints=false)` returns the default printing of a source-language card name. Set `all_prints` to list every printing.
- `search_cards(...)` searches with structured fields and returns one page of candidates.
- `get_card(scryfall_id)` returns one candidate.
- `cache_art(scryfall_id, kind="png")` downloads or reuses a cached image and returns a local path.

`kind` may be `png`, `art`, or `art_crop`.

## Enabled `search_cards` fields

`name`, `set_code`, `collector_number`, `artist`, `art_tags`, `kind`, `colors`, `color_match`, `color_identity`, `color_identity_match`, `types`, `keywords`, `oracle_text`, `function_tags`, `mana_value`, `mana_value_match`, `rarity`, `rarity_match`, `format`, `layouts`, `year`, `year_match`, `language`, `border`, `frame`, `finishes`, `unique`, `order`, `direction`, `page`, `exclude`, `any_of`.

Comparison fields use `at_least`, `at_most`, `exactly`, `more_than`, `less_than`, or `not`. `oracle_text` cannot be the only search field.

## Disabled fields

The catalog in [`search.py`](search.py) still compiles the rest of the Scryfall search syntax, including price, cube, EDHREC, exact mana symbols, power and toughness, flavor text, promo channels, regular expressions, and display-only hints. Those fields are disabled so agents do not see them. To reopen one, set `enabled=True` on that field and add the matching argument to `search_cards` in [`server.py`](server.py).

## Config

`TSUKAIMA_MCP_CONFIG` must include `topic_id`. `episode_id` is optional. `TSUKAIMA_ASSETS_DIR` selects the asset root. Cached files stay outside the repository.
