# agent-tsukaima

agent for your enthusiasms: weekly report

Tsukaima is an open-source base for controllable multimodal weekly-report video agents. The first topic is MTGWeekly, a Magic: The Gathering metagame weekly.

## Requirements

- [Python](https://www.python.org/) >=3.12
- [uv](https://docs.astral.sh/uv/)
- [Node.js](https://nodejs.org/) >=20
- [pnpm](https://pnpm.io/)
- [FFmpeg](https://ffmpeg.org/)
- [ffprobe](https://ffmpeg.org/ffprobe.html)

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
uv run tsukaima render --fixture fixtures/test-topic/episodes/one/timeline.json
uv run tsukaima preview --fixture fixtures/test-topic/episodes/one/timeline.json
uv run tsukaima speak --fixture fixtures/mtg-weekly/episodes/sample/timeline.json
uv run tsukaima assets stats --topic <topic>
uv run tsukaima assets prune --topic <topic> --dry-run
uv run pytest
uv run ruff check
uv run ruff format --check
pnpm typecheck
```

`tsukaima render` validates a Timeline JSON file and renders it offline to `outputs/<topic>/<episode>.mp4`. Pass `--out <file>.mp4` to choose another location. `tsukaima preview` opens the same file in Remotion Studio. `tsukaima speak` synthesizes narration with the backend named by `TSUKAIMA_TTS_BACKEND` (default `edge`) and writes `outputs/<topic>/<episode>/06-timeline.aligned.json`. `speak` writes audio under the topic's asset directory, so that directory must sit outside the repository.

Available now: `render`, `preview`, `speak`, and `assets`. Not wired into a single pipeline yet: `tsukaima run` is still a placeholder; MCP servers can be declared, but the client does not start them; Agent orchestration, Scryfall lookup, and tournament data sources come in later phases.

`test-topic` ships with its media, so it renders in a fresh clone. See its [fixture notes](fixtures/test-topic/README.md). Media for real topics is kept outside the repository. After a fresh clone, follow the [MTGWeekly fixture notes](fixtures/mtg-weekly/README.md) to prepare media and render the sample.

Set `TSUKAIMA_RENDER_TEST=1` when running pytest to include a real render.

## Adding a topic

See [docs/topic-dev-guide.md](docs/topic-dev-guide.md) to add your own topic, templates, theme, and data sources.

## Contributing

See [CONTRIBUTING.md](CONTRIBUTING.md) for notes on working on Tsukaima itself.

## Layout

```text
packages/core/          Python CLI, contracts, and render command
packages/render/        Remotion composition and shared templates
packages/mcp-servers/   MCP servers, added in later phases
topics/mtg-weekly/      First topic: config, segments, analysis schema, theme, templates
topics/test-topic/      Neutral topic used by the core tests
fixtures/<topic>/       Offline sample analysis, script, and timeline per episode
assets/test-topic/      Small media files for the test topic
assets/<topic>          Local symlink to a real topic's media, gitignored
scripts/                macOS dependency install scripts and git hooks
docs/                   Project notes
outputs/                Generated episode artifacts, gitignored
private/                Local planning files, gitignored
```

## License

This project is licensed under the GNU General Public License v3.0. See [LICENSE](LICENSE).

Video rendering uses [Remotion](https://www.remotion.dev/). Remotion is source-available under its own license, not the GPL. Individuals and small teams can use the Remotion Free License; larger companies may need a paid Remotion license. Tsukaima does not relicense Remotion.

Speech synthesis can use [edge-tts](https://github.com/rany2/edge-tts), which talks to Microsoft Edge's online text-to-speech service. That service is not an official public API, and its license terms are separate from this project's GPL-3.0.

Magic: The Gathering card images are not included in this repository. The images referenced by the MTGWeekly sample are © Wizards of the Coast LLC and are not covered by the GPL-3.0. See the [fixture notes](fixtures/mtg-weekly/README.md) for their [Scryfall](https://scryfall.com/) sources and artists. Tsukaima is unofficial Fan Content permitted under the [Fan Content Policy](https://company.wizards.com/en/legal/fancontentpolicy). Not approved/endorsed by Wizards. Portions of the materials used are property of Wizards of the Coast. ©Wizards of the Coast LLC.
