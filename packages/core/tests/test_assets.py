import csv
import io
import json
import shutil
from datetime import UTC, datetime, timedelta

import pytest
from typer.testing import CliRunner

from tsukaima import render
from tsukaima.assets import AssetStore, CachePolicy, FetchedAsset, MediaDirs, media_dirs, open_store
from tsukaima.base import ContractError
from tsukaima.cli import app
from tsukaima.markers import EntityRef
from tsukaima.timeline import Timeline

ALPHA = EntityRef(kind="SUBJECT", name="Alpha")
runner = CliRunner()


def fetched(content=b"1234", entity=ALPHA):
    return FetchedAsset(
        content=content, extension=".png", media_type="image/png", entity=entity, credit="C"
    )


def never():
    raise AssertionError("fetched again")


class Clock:
    def __init__(self):
        self.now = datetime(2027, 1, 1, tzinfo=UTC)

    def __call__(self):
        return self.now

    def advance(self, days):
        self.now += timedelta(days=days)


@pytest.fixture
def clock():
    return Clock()


@pytest.fixture
def store(tmp_path, clock):
    (tmp_path / "store" / "demo").mkdir(parents=True)
    return open_store("demo", tmp_path / "store", clock)


def use(store, key, *episodes, **kwargs):
    for episode in episodes:
        store.get_or_fetch("src", key, lambda: fetched(**kwargs), episode_id=episode)


def test_fetch_once(tmp_path):
    store = AssetStore(tmp_path)
    first = store.get_or_fetch("src", "Some/Key:1", fetched)
    assert store.get_or_fetch("src", "Some/Key:1", never) == first
    assert first.relative_path.startswith("src/some-key-1-")
    assert first.to_asset().scope == "shared" and first.to_asset().credit == "C"
    assert store.get("src", "some-key-1") is None
    with pytest.raises(ValueError):
        store.get("../x", "k")
    with pytest.raises(ContractError, match="not recorded"):
        store.prune()


def test_damaged_asset_is_fetched_again(tmp_path):
    store = AssetStore(tmp_path)
    stored = store.get_or_fetch("src", "k", fetched)
    stored.path.write_bytes(b"1")
    assert store.get("src", "k") is None
    assert store.get_or_fetch("src", "k", fetched).path.read_bytes() == b"1234"
    assert [p.name for p in (tmp_path / "src").iterdir()] == [stored.path.parent.name]


def test_failed_fetch_leaves_nothing(tmp_path):
    store = AssetStore(tmp_path)

    def fail():
        raise OSError("offline")

    with pytest.raises(OSError):
        store.get_or_fetch("src", "k", fail)
    assert list(store.entries()) == []


def test_concurrent_writer_wins(tmp_path):
    store = AssetStore(tmp_path)

    def race():
        store.put("src", "k", fetched(b"first"))
        return fetched(b"second")

    assert store.get_or_fetch("src", "k", race).path.read_bytes() == b"first"


def test_replace_overwrites_and_put_keeps_existing(tmp_path):
    store = AssetStore(tmp_path)
    store.put("src", "k", fetched(b"first"))
    store.replace("src", "k", fetched(b"second"))
    replaced = store.get("src", "k")
    assert replaced is not None
    assert replaced.path.read_bytes() == b"second"
    store.put("src", "k", fetched(b"third"))
    kept = store.get("src", "k")
    assert kept is not None
    assert kept.path.read_bytes() == b"second"


def test_alias(tmp_path):
    store = AssetStore(tmp_path)
    assert store.lookup("Alpha") is None
    stored = store.put("src", "k", fetched())
    store.link("Alpha", "src", "k")
    assert store.lookup("Alpha") == stored
    assert list(store.entries()) == [stored]


def test_usage_counts_once_per_episode(store, clock):
    with pytest.raises(ContractError, match="episode_id"):
        store.get_or_fetch("src", "a", fetched)
    use(store, "a", "e1", "e1")
    clock.advance(7)
    store.link("alpha", "src", "a")
    store.lookup("alpha", episode_id="e2")
    use(store, "b", "e2")

    a, b = store.usage_stats()
    assert (a.key, a.uses, a.hit_rate, a.cached) == ("a", 2, 0.5, True)
    assert a.last_used - a.first_used == timedelta(days=7)
    assert [s.uses for s in store.usage_stats(since=clock.now)] == [1, 1]
    assert [s.key for s in store.usage_stats(until=clock.now)] == ["a"]
    [entity] = store.usage_stats(by="entity")
    assert (entity.entity_name, entity.uses, entity.assets) == ("Alpha", 2, 2)


def test_prune_keeps_frequent_assets_longer(store, clock):
    use(store, "rare", "e1")
    use(store, "common", "e1", "e2", "e3", "e4", "e5")
    clock.advance(90)
    assert store.prune() == []
    clock.advance(1)
    assert [p.key for p in store.prune(dry_run=True)] == ["rare"]
    assert store.get("src", "rare") is not None
    assert [p.key for p in store.prune()] == ["rare"]
    assert store.get("src", "rare") is None

    rare = store.usage_stats()[1]
    assert (rare.key, rare.uses, rare.cached, rare.entity_name) == ("rare", 1, False, "Alpha")
    use(store, "rare", "e6")
    assert {s.key: s.uses for s in store.usage_stats()}["rare"] == 2

    clock.advance(275)
    assert [p.key for p in store.prune()] == ["common", "rare"]


def test_prune_starts_clock_for_unknown_assets(store, clock):
    store.put("src", "old", fetched())
    clock.advance(500)
    assert store.prune(dry_run=True) == []
    assert store.prune() == []
    clock.advance(91)
    assert [p.key for p in store.prune()] == ["old"]


def test_prune_capacity(store, clock):
    use(store, "popular", "e1", "e2")
    use(store, "older", "e1")
    clock.advance(1)
    use(store, "newer", "e1")
    removed = store.prune(CachePolicy(max_bytes=4))
    assert [(p.key, p.reason) for p in removed] == [("older", "capacity"), ("newer", "capacity")]


def test_tracked_assets_are_not_managed():
    with pytest.raises(ContractError, match="inside the repository"):
        open_store("test-topic")


def test_cli(tmp_path):
    (tmp_path / "demo").mkdir()
    args = ["--topic", "demo", "--assets-dir", str(tmp_path)]
    assert "No asset usage" in runner.invoke(app, ["assets", "stats", *args]).stdout
    use(open_store("demo", tmp_path), "a", "e1")

    assert "src/a" in runner.invoke(app, ["assets", "stats", *args]).stdout
    out = runner.invoke(app, ["assets", "stats", *args, "--by", "entity", "--format", "json"])
    assert json.loads(out.stdout)[0]["entity_name"] == "Alpha"
    out = runner.invoke(app, ["assets", "stats", *args, "--format", "csv"])
    assert list(csv.DictReader(io.StringIO(out.stdout)))[0]["uses"] == "1"
    out = runner.invoke(app, ["assets", "stats", *args, "--since", "2999-01-01"])
    assert "No asset usage" in out.stdout

    out = runner.invoke(app, ["assets", "prune", *args, "--max-bytes", "0", "--dry-run"])
    assert "Would remove 1 assets" in out.stdout
    out = runner.invoke(app, ["assets", "prune", *args, "--max-bytes", "0"])
    assert "Removed 1 assets" in out.stdout
    assert runner.invoke(app, ["assets", "stats", "--topic", "none"]).exit_code == 1


def test_media_through_symlink(topic, topics_dir, fixtures, assets_dir, tmp_path):
    link = assets_dir / "test-topic"
    shutil.move(link, tmp_path / "outside")
    link.symlink_to("../outside")
    props, _, _ = render.load_for_render(fixtures / "timeline.json", topics_dir, assets_dir)
    dirs = media_dirs(props.timeline, fixtures, assets_dir)
    assert dirs.shared == (tmp_path / "outside" / "shared").resolve()

    shutil.move(dirs.shared, tmp_path / "elsewhere")
    dirs.shared.symlink_to(tmp_path / "elsewhere")
    with pytest.raises(ContractError, match="real directory"):
        media_dirs(props.timeline, fixtures, assets_dir)
    shutil.rmtree(tmp_path / "outside")
    with pytest.raises(ContractError, match="broken symlink"):
        media_dirs(props.timeline, fixtures, assets_dir)


def test_media_fallback(topic, fixtures, timeline_data, tmp_path):
    timeline = Timeline.model_validate(timeline_data)
    dirs = media_dirs(timeline, fixtures, tmp_path)
    assert dirs == MediaDirs(episode=fixtures)
    (fixtures / "spot.png").write_bytes(b"x")
    with pytest.raises(ContractError, match="no shared asset directory"):
        render.prepare_timeline(timeline, topic, dirs)


def test_keep_survives_prune_and_renders(
    store, clock, topic, topics_dir, fixtures, assets_dir, tmp_path
):
    keep = store.root / "_keep"
    keep.mkdir(parents=True)
    kept = keep / "host.png"
    kept.write_bytes(b"keep-me")
    use(store, "gone", "e1")
    clock.advance(400)
    store.prune(CachePolicy(max_idle_days=0, max_bytes=0))
    assert kept.is_file()

    props, _, _ = render.load_for_render(fixtures / "timeline.json", topics_dir, assets_dir)
    dirs = media_dirs(props.timeline, fixtures, assets_dir)
    host = props.timeline.assets["host"]
    assert host.scope == "shared"
    render.prepare_timeline(props.timeline, topic, dirs)
    public = tmp_path / "public"
    staged = render.stage_media(props, dirs, public)
    assert (public / staged.timeline.assets["host"].path).is_file()


def test_stage_media(topics_dir, fixtures, assets_dir, tmp_path):
    props, _, _ = render.load_for_render(fixtures / "timeline.json", topics_dir, assets_dir)
    dirs = media_dirs(props.timeline, fixtures, assets_dir)
    (dirs.episode / "_shared").mkdir()
    shutil.move(dirs.episode / "spot.png", dirs.episode / "_shared" / "spot.png")
    props.timeline.assets["spot"].path = "_shared/spot.png"

    public = tmp_path / "public"
    staged = render.stage_media(props, dirs, public)
    assert staged.timeline.assets["dot"].path.startswith("__shared/")
    for asset in staged.timeline.assets.values():
        assert (public / asset.path).is_file()
    assert not props.timeline.assets["dot"].path.startswith("_")
