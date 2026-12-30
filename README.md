# agent-tsukaima

agent for your enthusiasms: weekly report

Tsukaima is an open-source base for controllable multimodal weekly-report video agents. The first topic is MTGWeekly, a Magic: The Gathering metagame weekly.

## Requirements

- Python 3.12 or newer
- [uv](https://docs.astral.sh/uv/)
- Node.js 20 or newer
- [pnpm](https://pnpm.io/)
- FFmpeg and ffprobe, needed from Phase 2 onward

See [docs/dependencies.md](docs/dependencies.md) for the full list of dependencies and their install scripts.

## Setup

On macOS, install every dependency with:

```bash
./scripts/install-all.sh
```

If uv and pnpm are already installed, you can also install the project packages directly:

```bash
uv sync --all-groups
pnpm install
```

Then create your local environment file:

```bash
cp .env.example .env
```

Fill in `.env` when a later phase starts calling a model API.

## Commands

```bash
uv run tsukaima --help
uv run tsukaima --version
uv run pytest
uv run ruff check
uv run ruff format --check
pnpm typecheck
pnpm studio
```

`tsukaima run` and `tsukaima render` are placeholders in Phase 0. They exit with an error until later phases implement them.

Remotion Studio opens a local preview of the placeholder composition.

## Layout

```text
packages/core/          Python CLI and, later, the pipeline
packages/render/        Remotion compositions
packages/mcp-servers/   MCP servers, added in later phases
topics/mtg-weekly/      First topic pack
fixtures/mtg-weekly/    Offline sample data
scripts/                macOS dependency install scripts
docs/                   Project notes
outputs/                Generated episode artifacts, gitignored
private/                Local planning files, gitignored
```

## License

This project is licensed under the GNU General Public License v3.0. See [LICENSE](LICENSE).

Video rendering uses [Remotion](https://www.remotion.dev/). Remotion is source-available under its own license, not the GPL. Individuals and small teams can use the Remotion Free License; larger companies may need a paid Remotion license. Tsukaima does not relicense Remotion.
