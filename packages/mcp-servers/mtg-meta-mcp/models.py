"""Normalized tournament records shared by both sources."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date


@dataclass
class CardCount:
    name: str
    quantity: int


@dataclass
class Decklist:
    id: str
    player_id: str
    mainboard: list[CardCount]
    sideboard: list[CardCount]
    archetype: str | None = None


@dataclass
class Player:
    id: str
    name: str
    rank: int | None = None
    points: int | None = None
    match_record: str | None = None
    decklist_ids: list[str] = field(default_factory=list)
    archetype: str | None = None


@dataclass
class Match:
    player1_id: str
    player2_id: str | None
    winner_id: str | None
    result: str | None = None
    is_bye: bool = False


@dataclass
class Tournament:
    id: str
    name: str
    date: date
    kind: str
    source: str
    tabletop: bool
    players: dict[str, Player]
    decklists: dict[str, Decklist]
    matches: list[Match]
