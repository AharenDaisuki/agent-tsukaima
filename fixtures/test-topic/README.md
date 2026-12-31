# Test fixture

A three-second sample for `topics/test-topic/`. The core tests use it, and its media is committed in `assets/test-topic/`.

```bash
uv run tsukaima preview --fixture fixtures/test-topic/episodes/one/timeline.json
uv run tsukaima render --fixture fixtures/test-topic/episodes/one/timeline.json
```

The pair scene uses the shared host image at `assets/test-topic/shared/_keep/host.png`. `tsukaima speak` needs an asset directory outside the repository, so use it with a real topic such as `mtg-weekly`.
