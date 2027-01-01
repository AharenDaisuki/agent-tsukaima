"""Compile structured Scryfall search fields into `/cards/search` parameters."""

from __future__ import annotations

from collections.abc import Callable, Mapping
from dataclasses import dataclass
from typing import Any

from tsukaima.base import ContractError

SEARCH_PAGE_SIZE_CARDS = 175
DEFAULT_PAGE = 1
MAX_QUERY_CHARS = 1000
DEFAULT_UNIQUE = "prints"
DEFAULT_MATCH = "at_least"
ALLOWED_UNIQUE = ("cards", "art", "prints")
ALLOWED_KINDS = ("png", "art", "art_crop")
MATCH_OPS = {
    "at_least": ">=",
    "at_most": "<=",
    "exactly": "=",
    "more_than": ">",
    "less_than": "<",
    "not": "!=",
}
COLOR_LETTERS = frozenset("wubrgc")
COLOR_NAMES = {
    "white": "w",
    "blue": "u",
    "black": "b",
    "red": "r",
    "green": "g",
    "colorless": "c",
}
RARITY_CODES = {
    "common": "c",
    "uncommon": "u",
    "rare": "r",
    "special": "s",
    "mythic": "m",
    "bonus": "b",
}
VISUAL_LAYOUTS = ("dfc", "transform", "mdfc", "full", "split", "flip", "meld")
FINISHES = ("foil", "nonfoil", "etched", "glossy")
BORDERS = ("black", "white", "silver", "borderless")
FRAMES = ("1993", "1997", "2003", "2015", "future")
ORDER_FIELDS = (
    "name",
    "set",
    "released",
    "rarity",
    "color",
    "usd",
    "tix",
    "eur",
    "cmc",
    "power",
    "toughness",
    "edhrec",
    "penny",
    "artist",
    "review",
)
DIRECTIONS = ("auto", "asc", "desc")
TEXT_FIELDS = ("oracle_text", "full_oracle_text", "oracle_regex", "full_oracle_regex")
CONTROL_FIELDS = ("kind", "unique", "order", "direction", "page", "exclude", "any_of")
Compile = Callable[[Any, Mapping[str, Any]], list[str]]


@dataclass(frozen=True)
class FieldSpec:
    """One structured search field. Disabled fields stay compiled but hidden from MCP."""

    name: str
    enabled: bool
    reason: str
    compile: Compile | None = None
    api_param: bool = False


def _quote(value: str) -> str:
    return '"' + value.replace('"', r"\"") + '"'


def _text(value: Any, label: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise ContractError(f"{label} must be a non-empty string")
    return value.strip()


def _strings(value: Any, label: str) -> list[str]:
    if isinstance(value, str):
        return [_text(value, label)]
    if not isinstance(value, list) or not value:
        raise ContractError(f"{label} must be a non-empty string or list of strings")
    return [_text(item, label) for item in value]


def _match(filters: Mapping[str, Any], key: str) -> str:
    raw = filters.get(key, DEFAULT_MATCH)
    if raw not in MATCH_OPS:
        allowed = ", ".join(MATCH_OPS)
        raise ContractError(f"unsupported {key} {raw!r}; use one of {allowed}")
    return MATCH_OPS[raw]


def _colors(value: Any, label: str) -> str:
    letters = []
    for item in _strings(value, label):
        token = item.lower()
        letter = COLOR_NAMES.get(token, token)
        if letter not in COLOR_LETTERS:
            raise ContractError(f"unsupported {label} value {item!r}")
        if letter not in letters:
            letters.append(letter)
    return "".join(letters)


def _compare(prefix: str, value: str, op: str) -> str:
    if op == "=":
        if prefix in {"c", "id"} and not value.isdigit():
            return f"{prefix}:{value}"
        if prefix == "r":
            return f"{prefix}:{value}"
        return f"{prefix}={value}"
    return f"{prefix}{op}{value}"


def _compile_name(value: Any, _filters: Mapping[str, Any]) -> list[str]:
    return [f"!{_quote(_text(value, 'name'))}"]


def _compile_set_code(value: Any, _filters: Mapping[str, Any]) -> list[str]:
    return [f"set:{_text(value, 'set_code').lower()}"]


def _compile_collector_number(value: Any, _filters: Mapping[str, Any]) -> list[str]:
    return [f"cn:{_text(str(value), 'collector_number')}"]


def _compile_artist(value: Any, _filters: Mapping[str, Any]) -> list[str]:
    return [f"artist:{_quote(_text(value, 'artist'))}"]


def _compile_art_tags(value: Any, _filters: Mapping[str, Any]) -> list[str]:
    return [f"art:{_quote(item)}" for item in _strings(value, "art_tags")]


def _compile_colors(value: Any, filters: Mapping[str, Any]) -> list[str]:
    return [_compare("c", _colors(value, "colors"), _match(filters, "color_match"))]


def _compile_color_identity(value: Any, filters: Mapping[str, Any]) -> list[str]:
    colors = _colors(value, "color_identity")
    return [_compare("id", colors, _match(filters, "color_identity_match"))]


def _compile_types(value: Any, _filters: Mapping[str, Any]) -> list[str]:
    return [f"t:{item}" for item in _strings(value, "types")]


def _compile_keywords(value: Any, _filters: Mapping[str, Any]) -> list[str]:
    return [f"kw:{_quote(item)}" for item in _strings(value, "keywords")]


def _compile_oracle_text(value: Any, _filters: Mapping[str, Any]) -> list[str]:
    return [f"o:{_quote(_text(value, 'oracle_text'))}"]


def _compile_function_tags(value: Any, _filters: Mapping[str, Any]) -> list[str]:
    return [f"function:{_quote(item)}" for item in _strings(value, "function_tags")]


def _compile_mana_value(value: Any, filters: Mapping[str, Any]) -> list[str]:
    if not isinstance(value, int) or isinstance(value, bool) or value < 0:
        raise ContractError("mana_value must be a non-negative integer")
    return [_compare("mv", str(value), _match(filters, "mana_value_match"))]


def _compile_rarity(value: Any, filters: Mapping[str, Any]) -> list[str]:
    rarity = _text(value, "rarity").lower()
    if rarity not in RARITY_CODES:
        allowed = ", ".join(RARITY_CODES)
        raise ContractError(f"unsupported rarity {value!r}; use one of {allowed}")
    match = filters.get("rarity_match", "exactly")
    if match not in MATCH_OPS:
        allowed = ", ".join(MATCH_OPS)
        raise ContractError(f"unsupported rarity_match {match!r}; use one of {allowed}")
    return [_compare("r", RARITY_CODES[rarity], MATCH_OPS[match])]


def _compile_format(value: Any, _filters: Mapping[str, Any]) -> list[str]:
    return [f"f:{_text(value, 'format').lower()}"]


def _compile_layouts(value: Any, _filters: Mapping[str, Any]) -> list[str]:
    layouts = []
    for item in _strings(value, "layouts"):
        layout = item.lower()
        if layout not in VISUAL_LAYOUTS:
            allowed = ", ".join(VISUAL_LAYOUTS)
            raise ContractError(f"unsupported layout {item!r}; use one of {allowed}")
        layouts.append(f"is:{layout}")
    return layouts


def _compile_year(value: Any, filters: Mapping[str, Any]) -> list[str]:
    if not isinstance(value, int) or isinstance(value, bool):
        raise ContractError("year must be an integer")
    match = filters.get("year_match", "exactly")
    if match not in MATCH_OPS:
        allowed = ", ".join(MATCH_OPS)
        raise ContractError(f"unsupported year_match {match!r}; use one of {allowed}")
    return [_compare("year", str(value), MATCH_OPS[match])]


def _compile_language(value: Any, _filters: Mapping[str, Any]) -> list[str]:
    return [f"lang:{_text(value, 'language').lower()}"]


def _compile_border(value: Any, _filters: Mapping[str, Any]) -> list[str]:
    border = _text(value, "border").lower()
    if border not in BORDERS:
        allowed = ", ".join(BORDERS)
        raise ContractError(f"unsupported border {value!r}; use one of {allowed}")
    return [f"border:{border}"]


def _compile_frame(value: Any, _filters: Mapping[str, Any]) -> list[str]:
    frame = _text(str(value), "frame")
    if frame not in FRAMES:
        allowed = ", ".join(FRAMES)
        raise ContractError(f"unsupported frame {value!r}; use one of {allowed}")
    return [f"frame:{frame}"]


def _compile_finishes(value: Any, _filters: Mapping[str, Any]) -> list[str]:
    finishes = []
    for item in _strings(value, "finishes"):
        finish = item.lower()
        if finish not in FINISHES:
            allowed = ", ".join(FINISHES)
            raise ContractError(f"unsupported finish {item!r}; use one of {allowed}")
        finishes.append(f"is:{finish}")
    return finishes


def _compile_color_count(value: Any, filters: Mapping[str, Any]) -> list[str]:
    if not isinstance(value, int) or isinstance(value, bool) or value < 0:
        raise ContractError("color_count must be a non-negative integer")
    return [_compare("c", str(value), _match(filters, "color_count_match"))]


def _compile_color_alias(value: Any, _filters: Mapping[str, Any]) -> list[str]:
    return [f"c:{_text(value, 'color_alias').lower()}"]


def _compile_has_indicator(_value: Any, _filters: Mapping[str, Any]) -> list[str]:
    return ["has:indicator"]


def _compile_type_regex(value: Any, _filters: Mapping[str, Any]) -> list[str]:
    return [f"t:/{_text(value, 'type_regex')}/"]


def _compile_full_oracle_text(value: Any, _filters: Mapping[str, Any]) -> list[str]:
    return [f"fo:{_quote(_text(value, 'full_oracle_text'))}"]


def _compile_oracle_regex(value: Any, _filters: Mapping[str, Any]) -> list[str]:
    return [f"o:/{_text(value, 'oracle_regex')}/"]


def _compile_full_oracle_regex(value: Any, _filters: Mapping[str, Any]) -> list[str]:
    return [f"fo:/{_text(value, 'full_oracle_regex')}/"]


def _compile_name_regex(value: Any, _filters: Mapping[str, Any]) -> list[str]:
    return [f"name:/{_text(value, 'name_regex')}/"]


def _compile_flavor_regex(value: Any, _filters: Mapping[str, Any]) -> list[str]:
    return [f"ft:/{_text(value, 'flavor_regex')}/"]


def _compile_mana_cost(value: Any, filters: Mapping[str, Any]) -> list[str]:
    return [_compare("m", _text(value, "mana_cost"), _match(filters, "mana_match"))]


def _compile_mana_parity(value: Any, _filters: Mapping[str, Any]) -> list[str]:
    parity = _text(value, "mana_parity").lower()
    if parity not in {"even", "odd"}:
        raise ContractError("mana_parity must be even or odd")
    return [f"mv:{parity}"]


def _compile_flag(flag: str) -> Compile:
    def compile_flag(value: Any, _filters: Mapping[str, Any]) -> list[str]:
        if value is not True:
            raise ContractError(f"{flag} must be true when provided")
        return [f"is:{flag}"]

    return compile_flag


def _compile_devotion(value: Any, filters: Mapping[str, Any]) -> list[str]:
    return [_compare("devotion", _text(value, "devotion"), _match(filters, "devotion_match"))]


def _compile_produces(value: Any, filters: Mapping[str, Any]) -> list[str]:
    return [_compare("produces", _colors(value, "produces"), _match(filters, "produces_match"))]


def _compile_stat(name: str, prefix: str) -> Compile:
    def compile_stat(value: Any, filters: Mapping[str, Any]) -> list[str]:
        if isinstance(value, str) and value.lower() in {"pow", "tou", "power", "toughness"}:
            other = {"pow": "pow", "power": "pow", "tou": "tou", "toughness": "tou"}[value.lower()]
            return [_compare(prefix, other, _match(filters, f"{name}_match"))]
        if not isinstance(value, int) or isinstance(value, bool):
            raise ContractError(f"{name} must be an integer or power/toughness")
        return [_compare(prefix, str(value), _match(filters, f"{name}_match"))]

    return compile_stat


def _compile_card_flags(value: Any, _filters: Mapping[str, Any]) -> list[str]:
    return [f"is:{item.lower()}" for item in _strings(value, "card_flags")]


def _compile_include_extras(value: Any, _filters: Mapping[str, Any]) -> list[str]:
    if value is not True:
        raise ContractError("include_extras must be true when provided")
    return ["include:extras"]


def _compile_new_rarity(value: Any, _filters: Mapping[str, Any]) -> list[str]:
    if value is not True:
        raise ContractError("new_rarity must be true when provided")
    return ["new:rarity"]


def _compile_in_rarity(value: Any, _filters: Mapping[str, Any]) -> list[str]:
    rarity = _text(value, "in_rarity").lower()
    if rarity not in RARITY_CODES:
        raise ContractError(f"unsupported in_rarity {value!r}")
    return [f"in:{rarity}"]


def _compile_block(value: Any, _filters: Mapping[str, Any]) -> list[str]:
    return [f"b:{_text(value, 'block').lower()}"]


def _compile_group(value: Any, _filters: Mapping[str, Any]) -> list[str]:
    return [f"g:{_text(value, 'group').lower()}"]


def _compile_in_set(value: Any, _filters: Mapping[str, Any]) -> list[str]:
    return [f"in:{_text(value, 'in_set').lower()}"]


def _compile_set_type(value: Any, _filters: Mapping[str, Any]) -> list[str]:
    return [f"st:{_text(value, 'set_type').lower()}"]


def _compile_cube(value: Any, _filters: Mapping[str, Any]) -> list[str]:
    return [f"cube:{_text(value, 'cube').lower()}"]


def _compile_banned(value: Any, _filters: Mapping[str, Any]) -> list[str]:
    return [f"banned:{_text(value, 'banned').lower()}"]


def _compile_restricted(value: Any, _filters: Mapping[str, Any]) -> list[str]:
    return [f"restricted:{_text(value, 'restricted').lower()}"]


def _compile_edhrec(value: Any, filters: Mapping[str, Any]) -> list[str]:
    if not isinstance(value, int) or isinstance(value, bool) or value < 1:
        raise ContractError("edhrec must be a positive integer")
    return [_compare("edhrec", str(value), _match(filters, "edhrec_match"))]


def _compile_price(name: str) -> Compile:
    def compile_price(value: Any, filters: Mapping[str, Any]) -> list[str]:
        if not isinstance(value, int | float) or isinstance(value, bool) or value < 0:
            raise ContractError(f"{name} must be a non-negative number")
        return [_compare(name, str(value), _match(filters, f"{name}_match"))]

    return compile_price


def _compile_cheapest(value: Any, _filters: Mapping[str, Any]) -> list[str]:
    currency = _text(value, "cheapest").lower()
    if currency not in {"usd", "eur", "tix"}:
        raise ContractError("cheapest must be usd, eur, or tix")
    return [f"cheapest:{currency}"]


def _compile_flavor(value: Any, _filters: Mapping[str, Any]) -> list[str]:
    return [f"ft:{_quote(_text(value, 'flavor'))}"]


def _compile_watermark(value: Any, _filters: Mapping[str, Any]) -> list[str]:
    return [f"wm:{_text(value, 'watermark').lower()}"]


def _compile_artist_count(value: Any, filters: Mapping[str, Any]) -> list[str]:
    if not isinstance(value, int) or isinstance(value, bool) or value < 1:
        raise ContractError("artist_count must be a positive integer")
    return [_compare("artists", str(value), _match(filters, "artist_count_match"))]


def _compile_new_flag(flag: str) -> Compile:
    def compile_new(value: Any, _filters: Mapping[str, Any]) -> list[str]:
        if value is not True:
            raise ContractError(f"{flag} must be true when provided")
        return [f"new:{flag.split('_', 1)[1]}"]

    return compile_new


def _compile_stamp(value: Any, _filters: Mapping[str, Any]) -> list[str]:
    return [f"stamp:{_text(value, 'stamp').lower()}"]


def _compile_game(value: Any, _filters: Mapping[str, Any]) -> list[str]:
    return [f"game:{_text(value, 'game').lower()}"]


def _compile_in_game(value: Any, _filters: Mapping[str, Any]) -> list[str]:
    return [f"in:{_text(value, 'in_game').lower()}"]


def _compile_date(value: Any, filters: Mapping[str, Any]) -> list[str]:
    return [_compare("date", _text(value, "date"), _match(filters, "date_match"))]


def _compile_count(name: str) -> Compile:
    def compile_count(value: Any, filters: Mapping[str, Any]) -> list[str]:
        if not isinstance(value, int) or isinstance(value, bool) or value < 0:
            raise ContractError(f"{name} must be a non-negative integer")
        return [_compare(name, str(value), _match(filters, f"{name}_match"))]

    return compile_count


def _compile_prints_in_language(value: Any, _filters: Mapping[str, Any]) -> list[str]:
    return [f"in:{_text(value, 'prints_in_language').lower()}"]


def _compile_prefer(value: Any, _filters: Mapping[str, Any]) -> list[str]:
    return [f"prefer:{_text(value, 'prefer').lower()}"]


def _enabled(name: str, compile_fn: Compile | None = None, *, api_param: bool = False) -> FieldSpec:
    return FieldSpec(name, True, "", compile_fn, api_param)


def _disabled(name: str, reason: str, compile_fn: Compile | None = None) -> FieldSpec:
    return FieldSpec(name, False, reason, compile_fn)


FIELDS: dict[str, FieldSpec] = {
    spec.name: spec
    for spec in (
        _enabled("name", _compile_name),
        _enabled("set_code", _compile_set_code),
        _enabled("collector_number", _compile_collector_number),
        _enabled("artist", _compile_artist),
        _enabled("art_tags", _compile_art_tags),
        _enabled("kind", api_param=True),
        _enabled("colors", _compile_colors),
        _enabled("color_match", api_param=True),
        _enabled("color_identity", _compile_color_identity),
        _enabled("color_identity_match", api_param=True),
        _enabled("types", _compile_types),
        _enabled("keywords", _compile_keywords),
        _enabled("oracle_text", _compile_oracle_text),
        _enabled("function_tags", _compile_function_tags),
        _enabled("mana_value", _compile_mana_value),
        _enabled("mana_value_match", api_param=True),
        _enabled("rarity", _compile_rarity),
        _enabled("rarity_match", api_param=True),
        _enabled("format", _compile_format),
        _enabled("layouts", _compile_layouts),
        _enabled("year", _compile_year),
        _enabled("year_match", api_param=True),
        _enabled("language", _compile_language),
        _enabled("border", _compile_border),
        _enabled("frame", _compile_frame),
        _enabled("finishes", _compile_finishes),
        _enabled("unique", api_param=True),
        _enabled("order", api_param=True),
        _enabled("direction", api_param=True),
        _enabled("page", api_param=True),
        _enabled("exclude", api_param=True),
        _enabled("any_of", api_param=True),
        # Re-enable a field by setting enabled=True and exposing it on search_cards.
        _disabled(
            "color_count",
            "color lists already cover current visual search",
            _compile_color_count,
        ),
        _disabled("color_count_match", "paired with color_count"),
        _disabled(
            "color_alias",
            "guild and shard nicknames are unused for current art lookup",
            _compile_color_alias,
        ),
        _disabled(
            "has_indicator",
            "color indicator is unused for current art lookup",
            _compile_has_indicator,
        ),
        _disabled("type_regex", "regex is unstable for agents", _compile_type_regex),
        _disabled(
            "full_oracle_text",
            "oracle_text is enough for current card lookup",
            _compile_full_oracle_text,
        ),
        _disabled("oracle_regex", "regex is unstable for agents", _compile_oracle_regex),
        _disabled("full_oracle_regex", "regex is unstable for agents", _compile_full_oracle_regex),
        _disabled("name_regex", "regex is unstable for agents", _compile_name_regex),
        _disabled("flavor_regex", "regex is unstable for agents", _compile_flavor_regex),
        _disabled(
            "mana_cost",
            "exact mana symbols are unused for current weekly visuals",
            _compile_mana_cost,
        ),
        _disabled("mana_match", "paired with mana_cost"),
        _disabled(
            "mana_parity",
            "even or odd mana value is unused for current weekly visuals",
            _compile_mana_parity,
        ),
        _disabled(
            "hybrid",
            "hybrid mana is unused for current weekly visuals",
            _compile_flag("hybrid"),
        ),
        _disabled(
            "phyrexian",
            "Phyrexian mana is unused for current weekly visuals",
            _compile_flag("phyrexian"),
        ),
        _disabled(
            "devotion",
            "devotion is unused for current weekly visuals",
            _compile_devotion,
        ),
        _disabled("devotion_match", "paired with devotion"),
        _disabled(
            "produces",
            "produced mana is unused for current weekly visuals",
            _compile_produces,
        ),
        _disabled("produces_match", "paired with produces"),
        _disabled(
            "power",
            "power is unused for current weekly visuals",
            _compile_stat("power", "pow"),
        ),
        _disabled("power_match", "paired with power"),
        _disabled(
            "toughness",
            "toughness is unused for current weekly visuals",
            _compile_stat("toughness", "tou"),
        ),
        _disabled("toughness_match", "paired with toughness"),
        _disabled(
            "power_toughness",
            "power plus toughness is unused for current weekly visuals",
            _compile_stat("power_toughness", "pt"),
        ),
        _disabled("power_toughness_match", "paired with power_toughness"),
        _disabled(
            "loyalty",
            "loyalty is unused for current weekly visuals",
            _compile_stat("loyalty", "loy"),
        ),
        _disabled("loyalty_match", "paired with loyalty"),
        _disabled(
            "card_flags",
            "non-visual is: tags are unused for current art lookup",
            _compile_card_flags,
        ),
        _disabled(
            "include_extras",
            "extras and memorabilia widen results too far",
            _compile_include_extras,
        ),
        _disabled(
            "new_rarity",
            "reprint rarity history is unused for current art lookup",
            _compile_new_rarity,
        ),
        _disabled(
            "in_rarity",
            "historical rarity is unused for current art lookup",
            _compile_in_rarity,
        ),
        _disabled("block", "block codes are unused; set_code is enough", _compile_block),
        _disabled("group", "set groups are unused; set_code is enough", _compile_group),
        _disabled("in_set", "reprint history is unused for current art lookup", _compile_in_set),
        _disabled("set_type", "product type is unused for current art lookup", _compile_set_type),
        _disabled("cube", "cube lists are unused for current weekly visuals", _compile_cube),
        _disabled("banned", "ban lists are unused for current art lookup", _compile_banned),
        _disabled(
            "restricted",
            "restricted lists are unused for current art lookup",
            _compile_restricted,
        ),
        _disabled("edhrec", "EDHREC rank is unused for current weekly visuals", _compile_edhrec),
        _disabled("edhrec_match", "paired with edhrec"),
        _disabled("usd", "price is unused for video art selection", _compile_price("usd")),
        _disabled("usd_match", "paired with usd"),
        _disabled("eur", "price is unused for video art selection", _compile_price("eur")),
        _disabled("eur_match", "paired with eur"),
        _disabled("tix", "price is unused for video art selection", _compile_price("tix")),
        _disabled("tix_match", "paired with tix"),
        _disabled(
            "cheapest",
            "cheapest print is unused for video art selection",
            _compile_cheapest,
        ),
        _disabled("flavor", "flavor text is unused for current art lookup", _compile_flavor),
        _disabled("watermark", "watermarks are unused for current art lookup", _compile_watermark),
        _disabled(
            "artist_count",
            "artist count is unused for current art lookup",
            _compile_artist_count,
        ),
        _disabled("artist_count_match", "paired with artist_count"),
        _disabled(
            "new_art",
            "new-art history is unused for current art lookup",
            _compile_new_flag("new_art"),
        ),
        _disabled(
            "new_artist",
            "new-artist history is unused for current art lookup",
            _compile_new_flag("new_artist"),
        ),
        _disabled(
            "new_flavor",
            "new-flavor history is unused for current art lookup",
            _compile_new_flag("new_flavor"),
        ),
        _disabled("stamp", "security stamps are unused for current art lookup", _compile_stamp),
        _disabled(
            "hires",
            "high-resolution flags are unused; cache_art picks the image kind",
            _compile_flag("hires"),
        ),
        _disabled(
            "universes_beyond",
            "Universes Beyond is unused for current weekly visuals",
            _compile_flag("universesbeyond"),
        ),
        _disabled(
            "default_frame",
            "default-frame flags are unused for current art lookup",
            _compile_flag("default"),
        ),
        _disabled(
            "atypical",
            "atypical-frame flags are unused for current art lookup",
            _compile_flag("atypical"),
        ),
        _disabled("game", "game availability is unused for current art lookup", _compile_game),
        _disabled(
            "in_game",
            "game availability is unused for current art lookup",
            _compile_in_game,
        ),
        _disabled(
            "digital",
            "digital-only prints are unused for current art lookup",
            _compile_flag("digital"),
        ),
        _disabled("promo", "promo flags are unused for current art lookup", _compile_flag("promo")),
        _disabled(
            "spotlight",
            "story spotlights are unused for current art lookup",
            _compile_flag("spotlight"),
        ),
        _disabled("date", "year is enough for current art lookup", _compile_date),
        _disabled("date_match", "paired with date"),
        _disabled(
            "prints",
            "reprint counts are unused for current art lookup",
            _compile_count("prints"),
        ),
        _disabled("prints_match", "paired with prints"),
        _disabled("sets", "set counts are unused for current art lookup", _compile_count("sets")),
        _disabled("sets_match", "paired with sets"),
        _disabled(
            "paperprints",
            "paper reprint counts are unused for current art lookup",
            _compile_count("paperprints"),
        ),
        _disabled("paperprints_match", "paired with paperprints"),
        _disabled(
            "papersets",
            "paper set counts are unused for current art lookup",
            _compile_count("papersets"),
        ),
        _disabled("papersets_match", "paired with papersets"),
        _disabled(
            "prints_in_language",
            "language print history is unused for current art lookup",
            _compile_prints_in_language,
        ),
        _disabled(
            "prefer",
            "prefer is a Scryfall display hint, not an API filter",
            _compile_prefer,
        ),
        _disabled("include_multilingual", "multilingual extras are unused for current art lookup"),
        _disabled("include_variations", "rare variations are unused for current art lookup"),
        _disabled("funny", "funny cards widen results too far", _compile_flag("funny")),
        _disabled(
            "masterpiece",
            "masterpiece prints are unused for current art lookup",
            _compile_flag("masterpiece"),
        ),
        _disabled(
            "fetchland",
            "land-cycle shortcuts are unused; types can name the land",
            _compile_flag("fetchland"),
        ),
    )
}


def enabled_field_names() -> tuple[str, ...]:
    return tuple(name for name, spec in FIELDS.items() if spec.enabled)


def disabled_field_names() -> tuple[str, ...]:
    return tuple(name for name, spec in FIELDS.items() if not spec.enabled)


def _present(value: Any) -> bool:
    return value is not None and value != "" and value != [] and value != {}


def _compile_terms(
    filters: Mapping[str, Any], *, enabled_only: bool, skip: set[str] | None = None
) -> list[str]:
    skip = skip or set()
    terms: list[str] = []
    for name, value in filters.items():
        if name in skip or not _present(value):
            continue
        spec = FIELDS.get(name)
        if spec is None:
            raise ContractError(f"unknown search field {name!r}")
        if enabled_only and not spec.enabled:
            raise ContractError(
                f"search field {name!r} is disabled; {spec.reason}. "
                "Re-enable it in search.py to expose it again"
            )
        if spec.compile is None:
            continue
        terms.extend(spec.compile(value, filters))
    return terms


def _narrowing_fields(filters: Mapping[str, Any]) -> list[str]:
    names = []
    for name, value in filters.items():
        if name in TEXT_FIELDS or name in CONTROL_FIELDS or name.endswith("_match"):
            continue
        if _present(value):
            names.append(name)
    exclude = filters.get("exclude")
    if isinstance(exclude, Mapping):
        names.extend(_narrowing_fields(exclude))
    any_of = filters.get("any_of")
    if isinstance(any_of, list):
        for group in any_of:
            if isinstance(group, Mapping):
                names.extend(_narrowing_fields(group))
    return names


def compile_search(filters: Mapping[str, Any], *, enabled_only: bool = True) -> dict[str, Any]:
    """Return `/cards/search` parameters for structured filters."""
    unknown = [name for name in filters if name not in FIELDS]
    if unknown:
        raise ContractError(f"unknown search field {unknown[0]!r}")
    has_text = any(_present(filters.get(name)) for name in TEXT_FIELDS)
    if not _narrowing_fields(filters) and not has_text:
        raise ContractError("search_cards needs at least one narrowing field")
    if any(_present(filters.get(name)) for name in TEXT_FIELDS) and not _narrowing_fields(filters):
        raise ContractError("oracle text cannot be the only search field")

    terms = _compile_terms(filters, enabled_only=enabled_only, skip=set(CONTROL_FIELDS))
    exclude = filters.get("exclude")
    if _present(exclude):
        if not isinstance(exclude, Mapping):
            raise ContractError("exclude must be an object of search fields")
        terms.extend(
            f"-{term}"
            for term in _compile_terms(exclude, enabled_only=enabled_only, skip=set(CONTROL_FIELDS))
        )
    any_of = filters.get("any_of")
    if _present(any_of):
        if not isinstance(any_of, list) or not any_of:
            raise ContractError("any_of must be a non-empty list of search field objects")
        groups = []
        for group in any_of:
            if not isinstance(group, Mapping):
                raise ContractError("any_of items must be search field objects")
            group_terms = _compile_terms(group, enabled_only=enabled_only, skip=set(CONTROL_FIELDS))
            if not group_terms:
                raise ContractError("any_of items must include at least one search field")
            groups.append("(" + " ".join(group_terms) + ")")
        terms.append(" or ".join(groups) if len(groups) == 1 else "(" + " or ".join(groups) + ")")

    query = " ".join(terms)
    if not query:
        raise ContractError("search_cards needs at least one narrowing field")
    if len(query) > MAX_QUERY_CHARS:
        raise ContractError(f"compiled search query exceeds {MAX_QUERY_CHARS} characters")

    unique = filters.get("unique") or DEFAULT_UNIQUE
    if unique not in ALLOWED_UNIQUE:
        allowed = ", ".join(ALLOWED_UNIQUE)
        raise ContractError(f"unsupported unique {unique!r}; use one of {allowed}")
    page = filters.get("page") or DEFAULT_PAGE
    if not isinstance(page, int) or isinstance(page, bool) or page < DEFAULT_PAGE:
        raise ContractError("page must be an integer starting at 1")
    params: dict[str, Any] = {"q": query, "unique": unique, "page": page}
    if _present(filters.get("order")):
        order = _text(filters["order"], "order").lower()
        if order not in ORDER_FIELDS:
            allowed = ", ".join(ORDER_FIELDS)
            raise ContractError(f"unsupported order {order!r}; use one of {allowed}")
        params["order"] = order
    if _present(filters.get("direction")):
        direction = _text(filters["direction"], "direction").lower()
        if direction not in DIRECTIONS:
            allowed = ", ".join(DIRECTIONS)
            raise ContractError(f"unsupported direction {direction!r}; use one of {allowed}")
        params["dir"] = direction
    kind = filters.get("kind")
    if _present(kind):
        if kind not in ALLOWED_KINDS:
            allowed = ", ".join(ALLOWED_KINDS)
            raise ContractError(f"unsupported image kind {kind!r}; use one of {allowed}")
        params["kind"] = kind
    return params
