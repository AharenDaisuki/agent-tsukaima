# Contributing

This guide is for contributors working on Tsukaima itself. To build a topic, see the [Topic Development Guide](docs/topic-dev-guide.md).

## Keeping business assets out of git

Media and downloaded data for real topics live outside this repository. `./scripts/install-all.sh` installs a pre-commit hook that guards `assets/`. If you set up the project another way, run:

```bash
./scripts/install-hooks.sh
```

The hook in [`scripts/lib/asset_guard.py`](scripts/lib/asset_guard.py) rejects anything under `assets/` except the files in `assets/test-topic/`. It does not check other directories, so take care not to put business assets elsewhere. Run `python3 scripts/lib/asset_guard.py --all` to check the whole work tree.

## Changing the contracts

After editing the Timeline or theme models, run `uv run python -m tsukaima.codegen` to update the TypeScript types.
