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

Copy `.env.example` to `.env` before filling in keys. `.env` is gitignored; `.env.example` stays in the repository with empty `OPENAI_*` placeholders. `tsukaima plan` reads `OPENAI_BASE_URL`, `OPENAI_API_KEY`, and `OPENAI_MODEL` from the environment, and existing environment variables take priority over `.env`.

## Commands

```bash
uv run tsukaima --help
uv run tsukaima --version
uv run tsukaima render --fixture fixtures/test-topic/episodes/one/timeline.json
uv run tsukaima preview --fixture fixtures/test-topic/episodes/one/timeline.json
uv run tsukaima speak --fixture fixtures/mtg-weekly/episodes/sample/timeline.json
uv run tsukaima plan --topic mtg-weekly --week 2027-W01 --from-snapshot fixtures/mtg-weekly/episodes/sample/snapshot.json
uv run tsukaima assets stats --topic <topic>
uv run tsukaima assets prune --topic <topic> --dry-run
uv run tsukaima mcp list --topic my-topic
uv run tsukaima mcp tools --topic my-topic --server feed
uv run tsukaima mcp call --topic my-topic --server feed --tool echo --args '{"text":"hello"}'
uv run pytest
uv run ruff check
uv run ruff format --check
pnpm typecheck
```

`tsukaima render` validates a Timeline JSON file and renders it offline to `outputs/<topic>/<episode>.mp4`. Pass `--out <file>.mp4` to choose another location. `tsukaima preview` opens the same file in Remotion Studio. `tsukaima speak` synthesizes narration with the backend named by `TSUKAIMA_TTS_BACKEND` (default `edge`) and writes `outputs/<topic>/<episode>/06-timeline.aligned.json`. `speak` writes audio under the topic's asset directory, so that directory must sit outside the repository. `tsukaima mcp` lists the servers declared by a topic and can start one of them to list or call tools. Fetching data or caching media through MCP stays separate from rendering.

Available now: `render`, `preview`, `speak`, `plan`, `assets`, `mcp`, the stdio MCP client, Scryfall card lookup with local image cache, and weekly online-event statistics. The Scryfall MCP exposes `resolve_card`, structured `search_cards`, `get_card`, and `cache_art`. Agents pass search fields such as name, set, artist, colors, and type; they do not write Scryfall query syntax. The mtg-meta MCP reads Videre Project and mtg-meta-analyzer data for a chosen format, keeps Videre Challenge, League, Qualifier, Showcase, and Championship events, caches analyzer paper-event JSON, and returns the six weekly segment payloads from online events. `tsukaima plan` collects a weekly snapshot unless `--from-snapshot` is given, then runs Analyst, Scriptwriter, and Director against that snapshot and writes `01-meta-snapshot.json`, `02-analysis.json`, `03-script.md`, and `04-timeline.json`. `tsukaima run` is still a placeholder; TTS, rendering, and static QC stay in a later phase.

`test-topic` ships with its media, so it renders in a fresh clone. See its [fixture notes](fixtures/test-topic/README.md). Media for real topics is kept outside the repository. After a fresh clone, follow the [MTGWeekly fixture notes](fixtures/mtg-weekly/README.md) to prepare media and render the sample.

Set `TSUKAIMA_RENDER_TEST=1` when running pytest to include a real render. Set `TSUKAIMA_LLM_TEST=1` to run the live planning check against a local snapshot.

## Adding a topic

See [docs/topic-dev-guide.md](docs/topic-dev-guide.md) to add your own topic, templates, theme, and data sources.

## Contributing

See [CONTRIBUTING.md](CONTRIBUTING.md) for notes on working on Tsukaima itself.

## Layout

```text
packages/core/          Python CLI, contracts, and render command
packages/render/        Remotion composition and shared templates
packages/mcp-servers/   Shared MCP servers, including Scryfall lookup and weekly tournament statistics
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

Magic: The Gathering card images are not included in this repository. Tsukaima looks up cards and downloads images from [Scryfall](https://scryfall.com/) and caches them outside the repository. Follow [Scryfall's API guidelines](https://scryfall.com/docs/api) when using that data. Weekly statistics come from the [Videre Project API](https://videreproject.com/api-reference) and [mtg-meta-analyzer](https://github.com/j6e/mtg-meta-analyzer) public JSON, and are cached outside the repository. Winrate Splitter and Card Impact follow the analyzer's published methods. The images referenced by the MTGWeekly sample are © Wizards of the Coast LLC and are not covered by the GPL-3.0. See the [fixture notes](fixtures/mtg-weekly/README.md) for their Scryfall sources and artists. Tsukaima is unofficial Fan Content permitted under the [Fan Content Policy](https://company.wizards.com/en/legal/fancontentpolicy). Not approved/endorsed by Wizards. Portions of the materials used are property of Wizards of the Coast. ©Wizards of the Coast LLC.
