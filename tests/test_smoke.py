"""Smoke tests for jellycast_graph using fixture Jellyfin API data (no live server)."""

import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from jellycast_graph import build_graph_data, render_html

FIXTURE_ITEMS = [
    {
        "Id": "movie-1",
        "Name": "The Great Heist",
        "ProductionYear": 2018,
        "People": [
            {"Id": "actor-a", "Name": "Ada Lovelace", "Type": "Actor"},
            {"Id": "actor-b", "Name": "Grace Hopper", "Type": "Actor"},
            {"Id": "director-1", "Name": "Some Director", "Type": "Director"},
        ],
    },
    {
        "Id": "movie-2",
        "Name": "Return of the Heist",
        "ProductionYear": 2020,
        "People": [
            {"Id": "actor-b", "Name": "Grace Hopper", "Type": "Actor"},
            {"Id": "actor-c", "Name": "Margaret Hamilton", "Type": "Actor"},
        ],
    },
    {
        "Id": "series-1",
        "Name": "Unrelated Show",
        "ProductionYear": 2015,
        "People": [
            {"Id": "actor-d", "Name": "Katherine Johnson", "Type": "Actor"},
        ],
    },
]


def test_build_graph_data_runs_end_to_end():
    graph = build_graph_data(FIXTURE_ITEMS)

    assert graph["stats"]["title_count"] == 3
    # actors a, b, c, d
    assert graph["stats"]["actor_count"] == 4
    # bridge between actor-b (Grace Hopper) who appears in both heist movies
    assert graph["stats"]["bridge_edge_count"] >= 1

    bridge_pairs = {(e["from"], e["to"]) for e in graph["bridge_edges"]}
    assert any("actor-b" in a or "actor-b" in b for a, b in bridge_pairs)


def test_build_graph_data_ignores_non_actor_people():
    graph = build_graph_data(FIXTURE_ITEMS)
    labels = {n["label"] for n in graph["nodes"]}
    assert "Some Director" not in labels


def test_build_graph_data_empty_input():
    graph = build_graph_data([])
    assert graph["nodes"] == []
    assert graph["edges"] == []
    assert graph["stats"]["title_count"] == 0
    assert graph["stats"]["actor_count"] == 0


def test_render_html_produces_valid_self_contained_html():
    graph = build_graph_data(FIXTURE_ITEMS)
    output = render_html(graph, title="Test Graph")

    assert output.strip().startswith("<!DOCTYPE html>")
    assert "<html" in output and "</html>" in output
    assert "vis-network" in output
    assert "Test Graph" in output
    # Ensure node/edge data was serialized into the page
    assert "Ada Lovelace" in output
    assert "Grace Hopper" in output
    # Basic tag balance sanity check
    assert output.count("<script") == output.count("</script>")
    assert re.search(r"const nodesData = new vis\.DataSet", output)


def test_render_html_handles_empty_graph():
    graph = build_graph_data([])
    output = render_html(graph)
    assert "<!DOCTYPE html>" in output
    assert "vis-network" in output
