# Dependencies

The install scripts in [`scripts/`](../scripts/) support macOS only. They use Homebrew for system tools, uv for Python packages, and pnpm for frontend packages.

To install everything in the right order, run:

```bash
./scripts/install-all.sh
```

Each dependency also has its own script. Every script can be run from any directory and is safe to run again. If a prerequisite is missing, the script stops and names the script to run first.

## System tools

| Dependency | Version | Purpose | Prerequisites | Install script |
| --- | --- | --- | --- | --- |
| Homebrew | Latest | Installs the system tools below | None | [`scripts/install/homebrew.sh`](../scripts/install/homebrew.sh) |
| uv | Latest | Manages Python, the virtual environment, and Python packages | Homebrew | [`scripts/install/uv.sh`](../scripts/install/uv.sh) |
| Python | 3.13 (3.12 or newer supported) | Runs the CLI and tests; the script also creates `.venv` | uv | [`scripts/install/python.sh`](../scripts/install/python.sh) |
| Node.js | 20 or newer | Runs the Remotion toolchain | Homebrew | [`scripts/install/node.sh`](../scripts/install/node.sh) |
| pnpm | 12.29 or newer | Manages frontend packages | Homebrew | [`scripts/install/pnpm.sh`](../scripts/install/pnpm.sh) |
| FFmpeg (includes ffprobe) | Latest | Measures and checks audio and video from Phase 2 onward | Homebrew | [`scripts/install/ffmpeg.sh`](../scripts/install/ffmpeg.sh) |
| Chrome Headless Shell | Chosen by Remotion | Renders frames for Remotion | Node.js, `@remotion/cli`, `remotion`, `react`, `react-dom` | [`scripts/install/chrome-headless-shell.sh`](../scripts/install/chrome-headless-shell.sh) |

The Homebrew, uv, Node.js, pnpm, and FFmpeg scripts skip tools that are already installed and meet the version requirement. The Python script reuses an existing `.venv`. Otherwise it reuses a Python 3.13 interpreter already on the machine, or downloads one with uv.

## Python packages

Versions are the ones locked in [`uv.lock`](../uv.lock). Each script installs the package and its transitive dependencies into `.venv` and keeps packages that are already there.

| Dependency | Version | Purpose | Prerequisites | Install script |
| --- | --- | --- | --- | --- |
| `typer` | 0.31.1 | Builds the command-line interface | uv, Python | [`scripts/install/python/typer.sh`](../scripts/install/python/typer.sh) |
| `pydantic` | 2.14.4 | Defines and validates the topic, analysis, and timeline contracts | uv, Python | [`scripts/install/python/pydantic.sh`](../scripts/install/python/pydantic.sh) |
| `jsonschema` | 4.26.0 | Validates analysis fields and template data against JSON Schemas | uv, Python | [`scripts/install/python/jsonschema.sh`](../scripts/install/python/jsonschema.sh) |
| `edge-tts` | 7.4.3 | Synthesizes scene narration with Microsoft Edge voices | uv, Python | [`scripts/install/python/edge-tts.sh`](../scripts/install/python/edge-tts.sh) |
| `python-dotenv` | 1.2.5 | Loads `.env` without overriding variables that are already set | uv, Python | [`scripts/install/python/python-dotenv.sh`](../scripts/install/python/python-dotenv.sh) |
| `mcp` | 2.4.1 | Starts declared MCP servers over stdio and calls their tools | uv, Python | [`scripts/install/python/mcp.sh`](../scripts/install/python/mcp.sh) |
| `langgraph` | 1.3.6 | Runs the fixed Analyst, Scriptwriter, and Director graph | uv, Python | [`scripts/install/python/langgraph.sh`](../scripts/install/python/langgraph.sh) |
| `openai` | 3.77.0 | Calls an OpenAI-compatible chat model | uv, Python | [`scripts/install/python/openai.sh`](../scripts/install/python/openai.sh) |
| `pytest` | 9.2.0 | Runs tests (development) | uv, Python | [`scripts/install/python/pytest.sh`](../scripts/install/python/pytest.sh) |
| `ruff` | 0.17.8 | Lints and formats Python code (development) | uv, Python | [`scripts/install/python/ruff.sh`](../scripts/install/python/ruff.sh) |
| `tsukaima` | 0.1.0 (local) | Provides the `tsukaima` command from `packages/core` | uv, Python, `typer`, `pydantic`, `jsonschema` | [`scripts/install/python/tsukaima.sh`](../scripts/install/python/tsukaima.sh) |

## Frontend packages

Versions are pinned in [`packages/render/package.json`](../packages/render/package.json) and locked in [`pnpm-lock.yaml`](../pnpm-lock.yaml). Each script installs the package and its transitive dependencies and keeps direct dependencies that are already installed.

| Dependency | Version | Purpose | Prerequisites | Install script |
| --- | --- | --- | --- | --- |
| `react` | 19.2.3 | Builds video scenes as components | Node.js, pnpm | [`scripts/install/node/react.sh`](../scripts/install/node/react.sh) |
| `react-dom` | 19.2.3 | Renders React components to the DOM | Node.js, pnpm | [`scripts/install/node/react-dom.sh`](../scripts/install/node/react-dom.sh) |
| `remotion` | 4.0.552 | Defines video compositions | Node.js, pnpm | [`scripts/install/node/remotion.sh`](../scripts/install/node/remotion.sh) |
| `@remotion/cli` | 4.0.552 | Runs Remotion Studio and renders videos | Node.js, pnpm | [`scripts/install/node/remotion-cli.sh`](../scripts/install/node/remotion-cli.sh) |
| `@remotion/google-fonts` | 4.0.552 | Loads open-license title and body fonts before the first frame | Node.js, pnpm, Remotion | [`scripts/install/node/remotion-google-fonts.sh`](../scripts/install/node/remotion-google-fonts.sh) |
| `typescript` | 5.9.3 | Type-checks the render code (development) | Node.js, pnpm | [`scripts/install/node/typescript.sh`](../scripts/install/node/typescript.sh) |
| `@types/react` | 19.2.7 | Type definitions for React (development) | Node.js, pnpm | [`scripts/install/node/types-react.sh`](../scripts/install/node/types-react.sh) |
| `@types/react-dom` | 19.2.3 | Type definitions for React DOM (development) | Node.js, pnpm | [`scripts/install/node/types-react-dom.sh`](../scripts/install/node/types-react-dom.sh) |

## Transitive dependencies

The tables list direct dependencies only. See [`uv.lock`](../uv.lock) and [`pnpm-lock.yaml`](../pnpm-lock.yaml) for the full set of transitive dependencies.

## Adding a dependency

When you add a direct dependency:

1. Add it to the manifest and update the lockfile with `uv add` or `pnpm add`.
2. Copy a neighboring script in `scripts/install/python/` or `scripts/install/node/` and change the package name. For frontend packages, drop the leading `@` and replace `/` with `-` in the file name.
3. Add the script to `STEPS` in [`scripts/install-all.sh`](../scripts/install-all.sh).
4. Add a row to the matching table on this page.

`uv run pytest` fails if a direct dependency is missing from the scripts or from this page.
