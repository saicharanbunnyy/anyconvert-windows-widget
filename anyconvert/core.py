"""Converter registry and router.

Each converter is an edge (source format -> target format). convert() finds the
cheapest chain of edges, so adding one converter unlocks many new pairs.
"""
import heapq
import shutil
import tempfile
from dataclasses import dataclass
from pathlib import Path
from typing import Callable

from .engines import find

ALIASES = {"jpeg": "jpg", "tif": "tiff", "yml": "yaml", "htm": "html",
           "markdown": "md", "tgz": "tar.gz"}
LOSSY = 10  # cost of a step that drops layout or structure
# These steps only make sense on the user's own file, never mid-chain
# (otherwise a PNG could "become" an MP3, or a photo could "become" text).
FIRST_STEP_ONLY = {("gif", "mp4"), ("gif", "webm"), ("pdf", "txt")}


class ConversionError(Exception):
    pass


@dataclass(frozen=True)
class Edge:
    func: Callable[[Path, Path], None]
    cost: int
    tool: str | None  # external program required, if any


EDGES: dict[str, dict[str, Edge]] = {}


def register(sources, dests, func, cost=1, tool=None):
    for s in sources:
        for d in dests:
            if s == d:
                continue
            old = EDGES.setdefault(s, {}).get(d)
            if old is None or cost < old.cost:
                EDGES[s][d] = Edge(func, cost, tool)


def fmt(name: str) -> str:
    name = name.lower().lstrip(".")
    return ALIASES.get(name, name)


def detect(path) -> str:
    p = Path(path)
    if p.name.lower().endswith(".tar.gz"):
        return "tar.gz"
    return fmt(p.suffix)


def _search(src: str):
    """Dijkstra over available edges. Returns {format: [formats on the way]}."""
    best, queue, paths = {src: 0}, [(0, src, [src])], {}
    while queue:
        cost, node, path = heapq.heappop(queue)
        if node in paths:
            continue
        paths[node] = path
        if len(path) > 3 or (node == "gif" and node != src):  # max 3 steps
            continue
        for nxt, edge in EDGES.get(node, {}).items():
            if edge.tool and not find(edge.tool):
                continue
            if node != src and (node, nxt) in FIRST_STEP_ONLY:
                continue
            total = cost + edge.cost
            if total < best.get(nxt, 1 << 30):
                best[nxt] = total
                heapq.heappush(queue, (total, nxt, path + [nxt]))
    paths.pop(src, None)
    return paths


def targets(src: str) -> list[str]:
    return sorted(_search(fmt(src)))


def route(src: str, dst: str) -> list[str]:
    src, dst = fmt(src), fmt(dst)
    path = _search(src).get(dst)
    if not path:
        raise ConversionError(f"No route from '{src}' to '{dst}' on this machine")
    return path


def is_lossy(path: list[str]) -> bool:
    return any(EDGES[a][b].cost >= LOSSY for a, b in zip(path, path[1:]))


def convert(source, dest) -> Path:
    """Convert source to dest. Returns the file actually written.

    Multi-page results (e.g. a 3-page PDF to PNG) are written as dest + '.zip'.
    """
    source, dest = Path(source).resolve(), Path(dest).resolve()
    if not source.is_file():
        raise ConversionError(f"File not found: {source.name}")
    if source == dest:
        raise ConversionError("Input and output are the same file")
    path = route(detect(source), detect(dest))
    with tempfile.TemporaryDirectory() as tmp:
        current = source
        for i, (a, b) in enumerate(zip(path, path[1:])):
            step = Path(tmp) / str(i)
            step.mkdir()
            out = step / f"out.{b}"
            try:
                EDGES[a][b].func(current, out)
            except ConversionError:
                raise
            except Exception as e:
                raise ConversionError(f"{a} -> {b} failed: {e}") from e
            if not out.exists():
                bundle = step / f"out.{b}.zip"
                if bundle.exists() and i == len(path) - 2:
                    dest = dest.with_name(dest.name + ".zip")
                    out = bundle
                elif bundle.exists():
                    raise ConversionError("Multi-page result cannot be converted further")
                else:
                    raise ConversionError(f"{a} -> {b} produced no output")
            current = out
        dest.parent.mkdir(parents=True, exist_ok=True)
        shutil.move(current, dest)
    return dest


from . import converters  # noqa: E402,F401  (registers the edges)
