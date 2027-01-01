from tsukaima.sources import VisualAsset, WeeklySnapshot

from .helper import LABEL

DEFAULT_CANDIDATE_COUNT = 2


class FakeData:
    def __init__(self, label: str):
        self.label = f"{LABEL}-{label}"

    def get_weekly_snapshot(self, window):
        return WeeklySnapshot(window=window, language="en", source=self.label, data={})


class BrokenData:
    def get_weekly_snapshot(self, window):
        raise OSError("offline")


class FakeAssets:
    def __init__(self, prefix: str, count: int = DEFAULT_CANDIDATE_COUNT):
        self.prefix = prefix
        self.count = count

    def resolve(self, entity_ref):
        return [
            VisualAsset(
                asset_id=f"{self.prefix}-{entity_ref.name.lower()}-{i}",
                entity=entity_ref,
                path="dot.png",
                media_type="image/png",
                label=f"Option {i}",
            )
            for i in range(self.count)
        ]
