# JellyCast Graph

A CLI tool that reads your [Jellyfin](https://jellyfin.org/) library's cast
metadata and renders a single self-contained HTML page for exploring
**"which actors connect my movies/shows?"** — without leaving your library.

## Problem it solves

Jellyfin will show you an actor's own filmography, but not how *your
specific collection* interconnects: which actors bridge across titles you
own, or how you might know a face from three shows down the line. This tool
answers "where do I know this person from?" using only your own library
data.

## How it works

1. Connects to your Jellyfin server via its REST API (your own server URL +
   API key — nothing third-party, no accounts created on your behalf).
2. Pulls library items (movies/series) and their cast metadata.
3. Computes actor↔title and actor↔actor ("bridge") connections — actors who
   co-appear across titles.
4. Renders everything into one self-contained HTML file using
   [vis-network](https://visjs.github.io/vis-network/) loaded via CDN — no
   build step, no bundler. Open it in any browser.

The generated page has a simple focus/search box: type an actor or title
name to highlight it and its direct connections.

## Install & run

Requires Python 3.9+. No dependencies beyond the standard library.

```bash
# Run directly with uv (recommended, no venv needed)
uv run jellycast_graph.py --server https://jellyfin.example.com --api-key YOUR_API_KEY --output graph.html

# ...or with plain python3
python3 jellycast_graph.py --server https://jellyfin.example.com --api-key YOUR_API_KEY --output graph.html

# ...or via env vars
export JELLYFIN_SERVER=https://jellyfin.example.com
export JELLYFIN_API_KEY=YOUR_API_KEY
python3 jellycast_graph.py --output graph.html
```

Then open `graph.html` in your browser.

### CLI options

| Flag | Env var | Description |
|---|---|---|
| `--server` | `JELLYFIN_SERVER` | Jellyfin server base URL |
| `--api-key` | `JELLYFIN_API_KEY` | Jellyfin API key |
| `--output` | — | Output HTML file path (default `jellycast_graph.html`) |
| `--min-shared` | — | Minimum shared titles to draw an actor-actor bridge edge (default `1`) |
| `--item-types` | — | Comma-separated Jellyfin item types to include (default `Movie,Series`) |

Your API key and server URL are yours already (Jellyfin Dashboard →
API Keys) — this tool doesn't require any third-party or paid service.

## Development / tests

```bash
uv run pytest
# or
python3 -m pytest
```

Tests run against fixture (mock) Jellyfin API data — no live server needed.

## Why I built this

Spotted on r/selfhosted: someone had already hand-built a local script to
visualize cast connections across their Jellyfin library — bridging actors,
focus mode, "where do I know this person from" — and asked if a
ready-made tool existed. Nobody could point to one. This is that tool.

## License

MIT — see [LICENSE](./LICENSE).
