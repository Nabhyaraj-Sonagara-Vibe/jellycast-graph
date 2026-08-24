#!/usr/bin/env python3
"""
JellyCast Graph
================

A CLI tool that reads a Jellyfin library's cast metadata and renders a
self-contained HTML page for exploring "which actors connect my
movies/shows". No build step, no bundler — the HTML uses vis-network via a
CDN <script> tag.

Usage:
    uv run jellycast_graph.py --server https://jellyfin.local --api-key XXXX --output graph.html

    or with env vars:
    JELLYFIN_SERVER=https://jellyfin.local JELLYFIN_API_KEY=XXXX \
        python3 jellycast_graph.py --output graph.html

The script only talks to the Jellyfin server you point it at (your own
server, your own API key) — no third-party services, no paid APIs.
"""

from __future__ import annotations

import argparse
import html
import itertools
import json
import os
import sys
import urllib.error
import urllib.parse
import urllib.request
from collections import defaultdict
from typing import Any

VIS_NETWORK_CDN = "https://unpkg.com/vis-network@9.1.9/standalone/umd/vis-network.min.js"

DEFAULT_TIMEOUT = 20


# ---------------------------------------------------------------------------
# Jellyfin API access
# ---------------------------------------------------------------------------

class JellyfinClient:
    """Minimal Jellyfin REST client using only the stdlib."""

    def __init__(self, server: str, api_key: str, timeout: int = DEFAULT_TIMEOUT):
        self.server = server.rstrip("/")
        self.api_key = api_key
        self.timeout = timeout

    def _get(self, path: str, params: dict[str, Any] | None = None) -> dict:
        params = dict(params or {})
        params["api_key"] = self.api_key
        url = f"{self.server}{path}?{urllib.parse.urlencode(params)}"
        req = urllib.request.Request(url, headers={"Accept": "application/json"})
        with urllib.request.urlopen(req, timeout=self.timeout) as resp:
            data = resp.read()
        return json.loads(data)

    def get_library_items(self, item_types: str = "Movie,Series") -> list[dict]:
        """Fetch top-level library items (movies/series) with People included."""
        params = {
            "IncludeItemTypes": item_types,
            "Recursive": "true",
            "Fields": "People,Genres,ProductionYear",
        }
        result = self._get("/Items", params)
        return result.get("Items", [])


# ---------------------------------------------------------------------------
# Graph computation
# ---------------------------------------------------------------------------

def build_graph_data(items: list[dict], min_shared: int = 1) -> dict[str, Any]:
    """Compute actor/title connections from Jellyfin item metadata.

    Returns a dict with "nodes" and "edges" lists ready for vis-network,
    plus some summary stats.

    - Each *title* (Movie/Series) becomes a node of group "title".
    - Each *actor* (person with Type == "Actor") becomes a node of group "actor".
    - An edge connects an actor to each title they appear in.
    - Additionally, actor<->actor edges are computed for actors who co-appear
      in the same title (this is what lets you "bridge" across titles).
    """
    title_nodes: dict[str, dict] = {}
    actor_titles: dict[str, set[str]] = defaultdict(set)
    actor_names: dict[str, str] = {}

    for item in items:
        item_id = item.get("Id")
        name = item.get("Name", "Unknown Title")
        if not item_id:
            continue
        title_nodes[item_id] = {
            "id": f"title:{item_id}",
            "label": name,
            "group": "title",
            "year": item.get("ProductionYear"),
        }
        people = item.get("People") or []
        for person in people:
            if person.get("Type") != "Actor":
                continue
            person_id = person.get("Id") or person.get("Name")
            if not person_id:
                continue
            actor_names[person_id] = person.get("Name", "Unknown Actor")
            actor_titles[person_id].add(item_id)

    nodes: list[dict] = []
    edges: list[dict] = []
    seen_edge_ids: set[str] = set()

    for item_id, node in title_nodes.items():
        nodes.append(node)

    for actor_id, titles in actor_titles.items():
        actor_node_id = f"actor:{actor_id}"
        nodes.append(
            {
                "id": actor_node_id,
                "label": actor_names[actor_id],
                "group": "actor",
                "title_count": len(titles),
            }
        )
        for item_id in titles:
            edge_id = f"{actor_node_id}--title:{item_id}"
            if edge_id in seen_edge_ids:
                continue
            seen_edge_ids.add(edge_id)
            edges.append(
                {
                    "id": edge_id,
                    "from": actor_node_id,
                    "to": f"title:{item_id}",
                    "kind": "appears_in",
                }
            )

    # Actor <-> actor "bridge" edges: co-appearance in >= min_shared titles.
    bridge_edges: list[dict] = []
    actor_ids = list(actor_titles.keys())
    for a, b in itertools.combinations(actor_ids, 2):
        shared = actor_titles[a] & actor_titles[b]
        if len(shared) >= min_shared:
            edge_id = f"bridge:{a}--{b}"
            bridge_edges.append(
                {
                    "id": edge_id,
                    "from": f"actor:{a}",
                    "to": f"actor:{b}",
                    "kind": "co_appears",
                    "shared_count": len(shared),
                }
            )

    return {
        "nodes": nodes,
        "edges": edges,
        "bridge_edges": bridge_edges,
        "stats": {
            "title_count": len(title_nodes),
            "actor_count": len(actor_titles),
            "appearance_edge_count": len(edges),
            "bridge_edge_count": len(bridge_edges),
        },
    }


# ---------------------------------------------------------------------------
# HTML rendering
# ---------------------------------------------------------------------------

def render_html(graph: dict[str, Any], title: str = "JellyCast Graph") -> str:
    """Render a self-contained HTML page visualizing the graph via vis-network."""
    nodes = graph["nodes"]
    edges = graph["edges"] + graph["bridge_edges"]
    stats = graph["stats"]

    vis_nodes = []
    for n in nodes:
        color = "#7c5cff" if n["group"] == "actor" else "#2ec4b6"
        size = 14 if n["group"] == "actor" else 20
        vis_nodes.append(
            {
                "id": n["id"],
                "label": n["label"],
                "group": n["group"],
                "color": color,
                "size": size,
            }
        )

    vis_edges = []
    for e in edges:
        vis_edges.append(
            {
                "id": e["id"],
                "from": e["from"],
                "to": e["to"],
                "dashes": e["kind"] == "co_appears",
                "color": {"color": "#555555" if e["kind"] == "appears_in" else "#ff9f1c"},
            }
        )

    nodes_json = json.dumps(vis_nodes)
    edges_json = json.dumps(vis_edges)
    safe_title = html.escape(title)

    return f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<title>{safe_title}</title>
<script src="{VIS_NETWORK_CDN}"></script>
<style>
  html, body {{ margin: 0; padding: 0; height: 100%; font-family: -apple-system, sans-serif; background: #0f1117; color: #eee; }}
  #header {{ padding: 12px 16px; border-bottom: 1px solid #262a36; }}
  #header h1 {{ font-size: 16px; margin: 0 0 4px 0; }}
  #header p {{ margin: 0; font-size: 12px; color: #9aa0ab; }}
  #controls {{ padding: 8px 16px; border-bottom: 1px solid #262a36; display: flex; gap: 8px; align-items: center; }}
  #controls input {{ padding: 6px 8px; border-radius: 4px; border: 1px solid #333; background: #1a1d27; color: #eee; }}
  #network {{ width: 100%; height: calc(100% - 110px); }}
</style>
</head>
<body>
  <div id="header">
    <h1>{safe_title}</h1>
    <p>{stats['title_count']} titles · {stats['actor_count']} actors ·
       {stats['appearance_edge_count']} appearance links ·
       {stats['bridge_edge_count']} actor bridges</p>
  </div>
  <div id="controls">
    <input id="search" type="text" placeholder="Focus on actor or title name..." />
  </div>
  <div id="network"></div>
  <script>
    const nodesData = new vis.DataSet({nodes_json});
    const edgesData = new vis.DataSet({edges_json});
    const container = document.getElementById('network');
    const data = {{ nodes: nodesData, edges: edgesData }};
    const options = {{
      physics: {{ stabilization: true, barnesHut: {{ gravitationalConstant: -8000 }} }},
      interaction: {{ hover: true, tooltipDelay: 100 }},
      groups: {{
        actor: {{ shape: 'dot' }},
        title: {{ shape: 'box' }}
      }}
    }};
    const network = new vis.Network(container, data, options);

    // Focus-mode: typing a name highlights matching node + direct neighbors.
    document.getElementById('search').addEventListener('input', (ev) => {{
      const q = ev.target.value.trim().toLowerCase();
      if (!q) {{
        nodesData.forEach(n => nodesData.update({{ id: n.id, hidden: false }}));
        return;
      }}
      const matches = nodesData.get({{
        filter: n => n.label.toLowerCase().includes(q)
      }});
      const keepIds = new Set();
      matches.forEach(m => {{
        keepIds.add(m.id);
        network.getConnectedNodes(m.id).forEach(id => keepIds.add(id));
      }});
      nodesData.forEach(n => {{
        nodesData.update({{ id: n.id, hidden: !keepIds.has(n.id) }});
      }});
    }});
  </script>
</body>
</html>
"""


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------

def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Generate a cast-connection graph from a Jellyfin library.")
    parser.add_argument("--server", default=os.environ.get("JELLYFIN_SERVER"), help="Jellyfin server URL (or set JELLYFIN_SERVER)")
    parser.add_argument("--api-key", default=os.environ.get("JELLYFIN_API_KEY"), help="Jellyfin API key (or set JELLYFIN_API_KEY)")
    parser.add_argument("--output", default="jellycast_graph.html", help="Output HTML file path")
    parser.add_argument("--min-shared", type=int, default=1, help="Minimum shared titles to draw an actor-actor bridge edge")
    parser.add_argument("--item-types", default="Movie,Series", help="Comma-separated Jellyfin item types to include")
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)

    if not args.server or not args.api_key:
        print("Error: --server and --api-key (or JELLYFIN_SERVER / JELLYFIN_API_KEY) are required.", file=sys.stderr)
        return 2

    client = JellyfinClient(args.server, args.api_key)
    try:
        items = client.get_library_items(args.item_types)
    except (urllib.error.URLError, TimeoutError) as exc:
        print(f"Error contacting Jellyfin server: {exc}", file=sys.stderr)
        return 1

    graph = build_graph_data(items, min_shared=args.min_shared)
    output_html = render_html(graph)

    with open(args.output, "w", encoding="utf-8") as f:
        f.write(output_html)

    stats = graph["stats"]
    print(
        f"Wrote {args.output}: {stats['title_count']} titles, {stats['actor_count']} actors, "
        f"{stats['bridge_edge_count']} bridge connections."
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
