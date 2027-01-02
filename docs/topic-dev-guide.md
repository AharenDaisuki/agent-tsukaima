# Topic Development Guide

You can add a topic, its templates, and its visual style without editing `packages/`. Tsukaima finds them by directory layout. [`topics/mtg-weekly/`](../topics/mtg-weekly/) is a complete example.

Every contract file starts with `"schema_version": 1`. Files with another version are rejected.

## Add a topic

Create a directory named after the topic id:

```text
topics/my-topic/
  topic.json
  segments.json
  analysis.schema.json
  lexicon.json            optional
  theme.json              optional
  templates/              optional
  mcp/                    optional MCP servers used only by this topic
  tests/                  optional pytest tests
```

`topic.json`:

```json
{
  "schema_version": 1,
  "id": "my-topic",
  "name": "My Topic",
  "language": "en",
  "target_duration_sec": { "min": 60, "max": 120 },
  "script_style": {
    "tone": "Clear and brief.",
    "markers": {
      "SUBJECT": { "spoken": true, "target": "entity", "asset": "required" },
      "FIGURE": { "spoken": false, "target": "analysis_field" }
    }
  },
  "visual_kinds": { "portrait": "image" }
}
```

- `markers` defines the `[KIND: name]` markers allowed in scripts. With `"spoken": false` the marker is removed from narration. `target` says whether the name refers to an entity in the analysis or to one of its fields. `asset` says whether entities of that kind have visual assets: `"none"` (the default), `"optional"`, or `"required"`.
- `visual_kinds` adds your own kinds. Each one follows the rules of a built-in kind: `image` needs an `asset_id`, `chart` needs `data`, and `text` has no extra rule.

`segments.json`:

```json
{
  "schema_version": 1,
  "topic_id": "my-topic",
  "segments": [
    {
      "id": "ranking",
      "name": "Ranking",
      "required": true,
      "order": 1,
      "summary": "This week's ranking.",
      "analysis_fields": ["ranking"],
      "templates": ["ranking_list"],
      "required_templates": ["ranking_list"]
    }
  ]
}
```

A required segment must have all its `analysis_fields` in every analysis. An optional segment (`"required": false`) can be left out entirely. Once one of its own fields is present, the rest are required and the segment is expected to have a scene. `templates` lists the templates a scene may use. `required_templates` is optional; when it is set, every listed template must appear in that segment's scenes.

`analysis.schema.json` is a JSON Schema (draft 2020-12) for those fields, with a top-level `properties` object. Use constraints such as `"minItems": 1` when a field must not be empty. Give every string that can appear on screen a `maxLength`. Shared limits can live in `$defs` and be reused with local `$ref` values such as `"$ref": "#/$defs/screen_summary"`.

`analysis.json` is the structured weekly summary:

```json
{
  "schema_version": 1,
  "topic_id": "my-topic",
  "week": "2027-W01",
  "language": "en",
  "summary": "Alpha leads the ranking.",
  "entities": [{ "id": "alpha", "kind": "SUBJECT", "name": "Alpha" }],
  "fields": { "ranking": [3, 2, 1], "highlights": ["Alpha"] }
}
```

`topic.json` may also include `prompts` for later agent phases:

```json
"prompts": {
  "analyst": { "system": "Summarize the week.", "examples": [] },
  "scriptwriter": { "system": "Write spoken narration.", "examples": [] },
  "director": { "system": "Turn the script into scenes.", "examples": [] }
}
```

Each prompt has `system` and `examples`. Empty values are allowed. `tsukaima plan` first collects a weekly snapshot, or reuses `--from-snapshot`. The Analyst reads only that snapshot. After the Analyst draft passes schema checks, the planner verifies that entity ids and `(kind, name)` pairs are unique, that bindings can resolve every visual entity, and that required assets exist. Only then does it send the remaining prompts to the Scriptwriter and Director. A topic may keep `memory/episodes.jsonl`; if the file is missing, the Scriptwriter skips last-episode memory.

Optional `speech` configuration selects voices. Without it, Tsukaima uses a default Edge voice for the topic language. The default backend is `edge`.

```json
"speech": {
  "default_speaker": "host",
  "lexicon": "lexicon.json",
  "padding_ms": { "before": 250, "after": 350 },
  "speakers": {
    "host": {
      "backends": {
        "edge": { "voice": "en-US-AndrewNeural", "rate": 1.0 }
      },
      "styles": { "excited": "Energetic and upbeat." }
    }
  }
}
```

- `lexicon` points at a pronunciation dictionary in the topic directory.
- `speakers.<id>.backends` maps each TTS backend name to a voice. Optional `model` and `rate` are passed to that backend. `styles` declares the delivery names a scene may request.
- `speech.backends` registers a topic's own TTS backend with the same `entry` and `config` shape used by data sources.
- If a backend does not return word timestamps, `speak` estimates them from text length. Set `speech.aligner` to `"length"` or to an `entry` / `config` object to choose another aligner.

`lexicon.json` is a flat map from a word to the text sent to TTS:

```json
{ "MyTopic": "My Topic" }
```

The dictionary changes only the text sent to TTS. Subtitles and `words[]` keep the original wording.

## Add a template

Create `templates/<template-id>/` inside the topic. The directory name is the template id.

`template.json` lists the visuals the template expects:

```json
{
  "schema_version": 1,
  "description": "A ranked list.",
  "visuals": [
    {
      "kind": "chart",
      "data_schema": {
        "type": "object",
        "properties": { "items": { "type": "array", "items": { "type": "string" } } },
        "required": ["items"],
        "additionalProperties": false
      }
    }
  ]
}
```

Add `"role": "left"` to an entry to match the visual with that role, and `"optional": true` to allow it to be absent. A slot with `"repeat": true` can take several visuals with the same role; set `min_count` and `max_count` to bound that list. `"actions"` lists the cue actions the template accepts, such as `"highlight"`. Data is checked before rendering starts.

If a binding copies an analysis string onto the screen unchanged, the template `maxLength` must accept every value the analysis schema allows. A template `data_schema` may point at the topic analysis schema with a relative `$ref`, for example `"$ref": "../../analysis.schema.json#/$defs/screen_summary"`. Those references must stay inside the topic directory.

`index.tsx` default-exports a React component:

```tsx
import { getVisual, type TemplateProps, useTheme, visualData } from "@tsukaima/sdk";

export default function RankingList({ scene }: TemplateProps) {
  const { colors } = useTheme();
  const { items } = visualData<{ items: string[] }>(getVisual(scene, "chart"));
  return (
    <ol style={{ color: colors.text, fontSize: 48 }}>
      {items.map((item) => <li key={item}>{item}</li>)}
    </ol>
  );
}
```

- Lay out components on a 1920×1080 canvas, minus the narration area. Other output sizes are scaled to fit.
- Import helpers from `@tsukaima/sdk`, such as `getRole`, `getRoles`, `findRoles`, `getAsset`, `assetUrl`, `useEntrance`, `useCue`, and `useActiveCue`. See [`sdk.ts`](../packages/render/src/sdk.ts).
- A directory without `index.tsx` declares a template that is planned but cannot be rendered yet.
- Reusing the id of a built-in template (`title` or `closing`) replaces it for your topic.
- Put shared code in files or directories that start with `_`.

### Add rules for a visual

`rules` on a slot checks a visual together with its asset. Each rule has a `description` and a JSON Schema `schema` applied to `{"visual": {...}, "asset": {...}}`. `asset` is `null` when the visual has none. Store topic-specific facts in the asset's `metadata`. Rules run before rendering starts.

```json
"rules": [
  {
    "description": "An edited photo must show its credit.",
    "schema": {
      "if": {
        "properties": {
          "asset": {
            "type": "object",
            "properties": {
              "metadata": {
                "properties": { "edited": { "const": true } },
                "required": ["edited"]
              }
            }
          }
        }
      },
      "then": {
        "properties": { "visual": { "properties": { "credit": { "type": "string" } } } }
      }
    }
  }
]
```

Include `required` inside `if`. Without it the condition also holds when the property is absent.

## Change the visual style

`theme.json` overrides any part of [`theme.default.json`](../packages/render/theme.default.json):

```json
{
  "schema_version": 1,
  "colors": { "accent": "#e3b45a" },
  "narration": { "font_size": 42 },
  "transition_ms": 400
}
```

The default theme includes a title font, type scale, spacing, radii, and motion values. An existing `theme.json` can omit those keys. The built-in transitions are `cut`, `fade`, and `slide`. To add your own, list their names in `"transitions"` in `topic.json` and export them from `templates/_transitions.ts`:

```ts
import type { Transitions } from "@tsukaima/sdk";

const transitions: Transitions = {
  zoom: ({ enter, exit }) => ({ opacity: exit, transform: `scale(${0.8 + enter * 0.2})` }),
};

export default transitions;
```

## Add your own Python code

Sources, bindings, and checks refer to Python code as `package.module:name`. For example, `sources.api:ApiSource` is `ApiSource` in `sources/api.py` inside the topic. Use relative imports between your own modules. `render` and `preview` do not run this code, but the pipeline and `uv run pytest` do, so only use topics you trust.

## Connect data and asset sources

Declare any number of named sources in `topic.json`:

```json
"sources": {
  "data": {
    "main": { "entry": "sources.api:ApiSource", "config": { "region": "north" } },
    "extra": { "entry": "sources.extra:ExtraSource", "optional": true }
  },
  "assets": {
    "images": { "entry": "sources.images:ImageSource", "kinds": ["SUBJECT"] }
  }
}
```

Each entry is called with `config` as keyword arguments and must return an implementation of an interface from [`sources.py`](../packages/core/src/tsukaima/sources.py).

- A `DataSource` implements `get_weekly_snapshot(window) -> WeeklySnapshot`. Put choices such as a region or category in `config`. Snapshots stay separate under their source names. An `optional` source that fails is skipped with a warning.
- A `VisualAssetSource` implements `resolve(entity_ref) -> list[VisualAsset]`. Return the best candidate first and an empty list when nothing matches. Use `label` to tell candidates apart and `metadata` for facts your rules need.
- `kinds` limits an asset source to some marker kinds. Leave it out to serve all of them. Candidates from several sources are joined in declaration order, and every `asset_id` must be unique.

Complete weekly data source: [`topics/mtg-weekly/sources/weekly.py`](../topics/mtg-weekly/sources/weekly.py).

## Declare MCP servers

Name the MCP servers your topic uses in `topic.json`:

```json
"mcp_servers": {
  "feed": { "server": "feed-mcp", "config": { "region": "north" } }
}
```

Tsukaima looks for `mcp/feed-mcp/server.json` in the topic first and then in `packages/mcp-servers/feed-mcp/`. Set `TSUKAIMA_MCP_SERVERS_DIR` to use another shared directory. The server runs with its own directory as the working directory:

```json
{ "schema_version": 1, "command": "uv", "args": ["run", "python", "server.py"] }
```

The MCP client starts each declared server over stdio with that command, arguments, and working directory. It passes the server's `config` object as JSON in `TSUKAIMA_MCP_CONFIG`. If `TSUKAIMA_ASSETS_DIR` is set, the client forwards it as well. Use the client to list and call tools, then close the process. Topic code can resolve the same declarations from a topic directory with `resolve_topic_mcp_servers()`.

The same declarations are available from the command line, separate from rendering:

```bash
uv run tsukaima mcp list --topic my-topic
uv run tsukaima mcp tools --topic my-topic --server feed
uv run tsukaima mcp call --topic my-topic --server feed --tool echo --args '{"text":"hello"}'
```

`list` prints the declared names without starting a server. `tools` and `call` start the named declaration, then stop it. `--args` is a JSON object. An agent can use these commands to operate any MCP the topic declares.

MCP examples:

- Complete topic declaration: [`topics/mtg-weekly/topic.json`](../topics/mtg-weekly/topic.json)
- Shared card lookup and image cache: [`packages/mcp-servers/scryfall-mcp/README.md`](../packages/mcp-servers/scryfall-mcp/README.md)
- Shared weekly tournament statistics: [`packages/mcp-servers/mtg-meta-mcp/README.md`](../packages/mcp-servers/mtg-meta-mcp/README.md)

## Turn analysis fields into visuals

A binding builds the visuals for one template of a segment, so the numbers on screen come straight from the analysis. Add it to the segment in `segments.json`:

```json
"bindings": { "ranking_list": "bindings:ranking" }
```

```python
# bindings.py
from tsukaima.bindings import BindingContext, DraftVisual, VisualCandidate


def ranking(ctx: BindingContext) -> list[VisualCandidate]:
    visual = DraftVisual(kind="chart", data={"items": ctx.fields["ranking"][:5]})
    return [VisualCandidate(id="top", visuals=[visual])]
```

- `ctx` provides `segment`, `template`, `week`, `summary`, `entities`, and the `fields` the segment declares.
- Each candidate is one possible scene. Return several when a segment can span several scenes.
- For an image, set `entity=ctx.entity("SUBJECT", name)`. The entity must be in the analysis and its marker must allow assets.
- The output is checked against the template's slots and `data_schema`. Templates without a binding are left to the director.

See [`bindings.py`](../packages/core/src/tsukaima/bindings.py) for details.

## Add quality checks

For checks that go beyond one visual, declare functions in `topic.json`:

```json
"checks": { "credits": "checks:credits" }
```

```python
# checks.py
from tsukaima.checks import CheckContext, CheckIssue


def credits(ctx: CheckContext) -> list[CheckIssue]:
    return [
        CheckIssue(severity="warning", message=f"{asset_id} has no credit.")
        for asset_id, asset in ctx.timeline.assets.items()
        if not asset.credit
    ]
```

`ctx.analysis` may be `None`. `severity` is `"error"` (the default) or `"warning"`, and `scene` can name the affected scene. See [`checks.py`](../packages/core/src/tsukaima/checks.py).

## Store assets

Keep a topic's media and downloaded data in a directory outside the repository, and link it into `assets/`:

```bash
mkdir -p ../my-topic-assets/shared ../my-topic-assets/episodes
ln -s ../../my-topic-assets assets/my-topic
```

```text
assets/my-topic/
  shared/               assets reused across episodes
    _keep/              long-lived files that pruning never deletes
  episodes/<episode>/   media for one episode, such as narration audio
  usage.sqlite3         usage history, created automatically
```

`AssetStore` manages downloaded files under `shared/<namespace>/`. Directories whose names start with `_`, including `_keep/` and `_aliases/`, are left alone. Put presenter art, fonts, and other long-lived files in `shared/_keep/`. `_keep/` must be a real directory inside `shared/`; a symlink out of that tree is rejected.

Git ignores everything in `assets/` except `test-topic/`. Use `--assets-dir` or `TSUKAIMA_ASSETS_DIR` to read from another directory that holds one folder per topic.

In your asset source, go through the store so each file is downloaded once:

```python
from tsukaima.assets import FetchedAsset, open_store

store = open_store("my-topic")


def image_for(entity, episode_id):
    alias = f"{entity.kind}:{entity.name}"
    if stored := store.lookup(alias, episode_id=episode_id, entity=entity):
        return stored
    key = search(entity.name)  # a stable id from the provider
    stored = store.get_or_fetch(
        "provider",
        key,
        lambda: FetchedAsset(content=download(key), extension=".png", media_type="image/png"),
        episode_id=episode_id,
        entity=entity,
    )
    store.link(alias, "provider", key)
    return stored
```

Choose a `key` you know before downloading. `stored.to_asset()` gives the entry for a timeline. See [`assets.py`](../packages/core/src/tsukaima/assets.py).

### Usage and cleanup

The store counts one use per asset per episode. Inspect the history or export it:

```bash
uv run tsukaima assets stats --topic my-topic --since 2027-01-01 --by entity --format csv
```

`tsukaima assets prune --topic my-topic --dry-run` previews cleanup. Assets unused for 90 days are removed, or 365 days once they have been used in 5 episodes. `--max-bytes` also evicts the least used assets. Cleanup never runs on its own, keeps the usage history, and a removed asset is downloaded again when needed.

## Preview and render

Describe an episode in a Timeline JSON file, such as `fixtures/my-topic/episodes/sample/timeline.json`. An asset with `"scope": "shared"` is read from `assets/<topic>/shared/`. Long-lived shared files belong in `shared/_keep/`. Other assets and audio are read from `assets/<topic>/episodes/<episode_id>/`, or from beside the timeline when the topic has no asset directory.

```json
{
  "schema_version": 1,
  "topic_id": "my-topic",
  "episode_id": "sample",
  "target_duration_sec": { "min": 60, "max": 120 },
  "assets": {
    "host": {
      "path": "_keep/host.png",
      "media_type": "image/png",
      "source_url": "https://example.com/host",
      "credit": "Example Studio",
      "license": "CC-BY-4.0",
      "scope": "shared"
    }
  },
  "scenes": [
    {
      "id": "ranking",
      "segment": "ranking",
      "template": "ranking_list",
      "narration": "Here is this week's ranking.",
      "speaker": "host",
      "delivery": "excited",
      "duration_ms": 5000,
      "visuals": [
        { "kind": "chart", "data": { "items": ["First", "Second"] } },
        { "kind": "portrait", "asset_id": "host" }
      ],
      "cues": [
        { "action": "highlight", "target": "first", "char_offset": 0 }
      ]
    }
  ]
}
```

`speaker` and `delivery` are optional. An undeclared speaker or delivery is rejected before synthesis. `cues[]` mark positions in `narration`; `speak` fills `at_ms`. A scene with no cues keeps the template's default animation.

A runnable sample with committed media is [`fixtures/test-topic/episodes/one/timeline.json`](../fixtures/test-topic/episodes/one/timeline.json). See its [fixture notes](../fixtures/test-topic/README.md).

```bash
uv run tsukaima preview --fixture fixtures/my-topic/episodes/sample/timeline.json
uv run tsukaima render --fixture fixtures/my-topic/episodes/sample/timeline.json
```

To synthesize narration for a new topic:

1. Keep the topic's asset directory outside the repository. `speak` writes audio to `episodes/<episode>/speech/`.
2. Run `uv run tsukaima speak --fixture fixtures/my-topic/episodes/sample/timeline.json`.
3. Render `outputs/my-topic/sample/06-timeline.aligned.json`.

`uv run pytest` validates every topic in `topics/` and every `fixtures/*/episodes/*/timeline.json`. When a fixture has an `analysis.json` beside it, the test also runs the topic's bindings and checks. It also expands every analysis string that declares `maxLength` to that limit and runs the bindings again, so a template cannot silently accept a shorter string than the analysis schema. The tests neither look for your media files nor render your templates, so use `tsukaima preview` or `tsukaima render` to see the result.

## Keep topics outside the repository

Pass `--topics-dir <dir>` or set `TSUKAIMA_TOPICS_DIR`. If the render package is not in a Tsukaima checkout, point `TSUKAIMA_RENDER_DIR` at a copy of `packages/render` with its dependencies installed.
