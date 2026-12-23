"""Self-contained HTML rendering for a deterministic run comparison."""

from __future__ import annotations

import json
from collections.abc import Mapping
from html import escape
from pathlib import Path
from typing import Any


def _esc(value: object) -> str:
    return escape(str(value), quote=True)


def _event(event: Mapping[str, Any] | None) -> str:
    if event is None:
        return "—"
    body = event.get("body", {})
    detail = ""
    if event.get("kind") == "frame":
        detail = f" {body.get('direction')} CAN={body.get('can_id')} data={body.get('data')}"
    elif event.get("kind") == "decoded_signal":
        detail = f" {body.get('signal')}={body.get('value')}"
    elif event.get("kind") == "assertion":
        detail = f" {body.get('name')} passed={body.get('passed')} actual={body.get('actual')}"
    elif event.get("kind") == "scenario_step":
        detail = f" {body.get('action')}"
    elif event.get("kind") == "drop":
        detail = f" {body.get('reason')}"
    elif event.get("kind") == "bus_fault":
        detail = f" {body.get('rule')} {body.get('type')}"
    return f"{event.get('id')} t={event.get('time_us')} {event.get('kind')}{detail}"


def _provenance(comparison: Mapping[str, Any]) -> str:
    manifests = comparison.get("provenance", {})
    left = manifests.get("left")
    right = manifests.get("right")
    if left is None and right is None:
        return ""
    unique = (
        [("Both records", left)]
        if left == right
        else [("Left record", left), ("Right record", right)]
    )
    blocks: list[str] = []
    for side, manifest in unique:
        if manifest is None:
            blocks.append(f"<h3>{_esc(side)}</h3><p>no case provenance</p>")
            continue
        inputs = "".join(
            f"<li><code>{_esc(item['id'])}</code>: {_esc(item['kind'])} — "
            f"<strong>{_esc(item['classification'])}</strong>; "
            f"source {_esc(item.get('source_url') or item.get('artifact'))}; "
            f"revision {_esc(item.get('revision') or '—')}; license {_esc(item['license'])}; "
            f"{_esc(item['description'])}</li>"
            for item in manifest["inputs"]
        )
        blocks.append(
            f"<h3>{_esc(side)}</h3><p><strong>{_esc(manifest['claim_level'])}</strong>: "
            f"{_esc(manifest['claim'])}</p><p>{_esc(manifest['limitations'])}</p><ul>{inputs}</ul>"
        )
    return (
        '<section id="provenance"><h2>Evidence provenance and claim boundary</h2>'
        + "".join(blocks)
        + "</section>"
    )


def render_comparison(comparison: Mapping[str, Any]) -> str:
    changes = comparison.get("changes", [])
    rows = []
    for index, change in enumerate(changes, start=1):
        rows.append(
            f'<tr id="change-{index}"><td><a href="#change-{index}">{index}</a></td>'
            f"<td>{_esc(change.get('change'))}</td><td>{_esc(change.get('alignment'))}</td>"
            f"<td><code>{_esc(_event(change.get('left')))}</code></td>"
            f"<td><code>{_esc(_event(change.get('right')))}</code></td>"
            f"<td><pre>{_esc(json.dumps(change.get('differences', []), sort_keys=True, indent=2))}</pre></td></tr>"
        )
    input_rows = (
        "".join(
            f"<li><code>{_esc(item['path'])}</code>: {_esc(item['change'])} "
            f"<code>{_esc(item.get('left'))}</code> → <code>{_esc(item.get('right'))}</code></li>"
            for item in comparison.get("input_differences", [])
        )
        or "<li>none</li>"
    )
    first = comparison.get("first_observable_divergence")
    first_overall = comparison.get("first_divergence")
    if isinstance(first_overall, dict) and first_overall.get("kind") == "input":
        overall = f"pre-run input <code>{_esc(first_overall['difference']['path'])}</code>"
    elif first_overall:
        overall = '<a href="#change-1">runtime change #1</a>'
    else:
        overall = "none"
    first_link = (
        '<a href="#change-1">change #1</a>'
        if first
        else "none — runtime observations are identical"
    )
    status = "IDENTICAL" if comparison.get("identical") else "DIFFERENT"
    css = """
:root{color-scheme:light dark;--line:#7776;--accent:#4b82e8}body{font:15px system-ui,sans-serif;max-width:1400px;margin:auto;padding:1.5rem}table{border-collapse:collapse;width:100%}th,td{border-bottom:1px solid var(--line);padding:.45rem;text-align:left;vertical-align:top}code,pre{white-space:pre-wrap;overflow-wrap:anywhere}pre{margin:0}a{color:var(--accent)}.note{border-left:.3rem solid var(--accent);padding:.6rem 1rem;background:#7771}.badge{font-weight:700;font-size:1.15rem}
"""
    embedded = json.dumps(comparison, ensure_ascii=False, sort_keys=True).replace("<", "\\u003c")
    return (
        '<!DOCTYPE html>\n<html lang="en"><head><meta charset="utf-8">'
        '<meta name="viewport" content="width=device-width,initial-scale=1">'
        f"<title>Run comparison — {status}</title><style>{css}</style></head><body>"
        f'<h1>Run comparison</h1><p class="badge">{status}</p>'
        f'<p class="note">{_esc(comparison.get("causality_note"))}</p>'
        f"<p>Overall first divergence: {overall}</p>"
        f"<p>First observable runtime divergence: {first_link}</p>"
        f"<p>Left: <code>{_esc(comparison.get('left'))}</code><br>Right: <code>{_esc(comparison.get('right'))}</code></p>"
        f"{_provenance(comparison)}"
        f"<h2>Pre-run input differences</h2><ul>{input_rows}</ul>"
        "<h2>Chronological runtime differences</h2><table><thead><tr><th>#</th><th>change</th>"
        "<th>alignment</th><th>left</th><th>right</th><th>field differences</th></tr></thead>"
        f"<tbody>{''.join(rows)}</tbody></table>"
        f'<script type="application/json" id="comparison-data">{embedded}</script>'
        "</body></html>\n"
    )


def write_comparison(path: Path, comparison: Mapping[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(render_comparison(comparison), encoding="utf-8")


__all__ = ["render_comparison", "write_comparison"]
