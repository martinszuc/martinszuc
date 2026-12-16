#!/usr/bin/env python3
"""Give the snake SVGs a GitHub-style look (months, weekdays, total, legend) and slow them down."""
import datetime
import html
import os
import re
import sys

import generate

SLOWDOWN = float(os.environ.get("SNAKE_SLOWDOWN", "2.5"))
OUT = os.environ.get("OUT_DIR", "assets")
TEXT = {"light": "#59636e", "dark": "#848d97"}
MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]
STEP = 16  # distance between cells in the snk output
GRID_MARGIN = 24  # extra room on the left for weekday labels


def read_grid():
    """Return ({(col, row): date}, total contributions)."""
    cells, counts = generate.calendar()
    grid = {}
    for ident, day in cells.items():
        m = re.match(r"contribution-day-component-(\d+)-(\d+)$", ident)
        if m:
            grid[(int(m.group(2)), int(m.group(1)))] = datetime.date.fromisoformat(day)
    return grid, sum(counts.values())


def month_labels(grid):
    ncols = max(col for col, _ in grid) + 1
    labels, previous = [], None
    for col in range(ncols):
        day = grid.get((col, 0))
        if day is None:
            continue
        if day.month != previous:
            labels.append((col, day.month))
            previous = day.month
    if len(labels) > 1 and labels[1][0] - labels[0][0] < 3:
        labels.pop(0)
    return labels, ncols


def decorate(svg, theme, grid, total):
    color = TEXT[theme]
    labels, ncols = month_labels(grid)
    font = f"font-family:{generate.FONT};font-size:10px;fill:{color}"
    extra = [
        f'<text x="0" y="-20" style="font-family:{generate.FONT};font-size:12px;fill:{color}">'
        f'{total:,} contributions in the last year</text>'
    ]
    for col, month in labels:
        extra.append(f'<text x="{2 + STEP * col}" y="-6" style="{font}">{MONTHS[month - 1]}</text>')
    for row, name in ((1, "Mon"), (3, "Wed"), (5, "Fri")):
        extra.append(f'<text x="-8" y="{2 + STEP * row + 10}" text-anchor="end" style="{font}">{name}</text>')
    right = 2 + STEP * (ncols - 1) + 12
    squares = right - 30 - 5 * STEP + 4
    extra.append(f'<text x="{squares - 6}" y="150" text-anchor="end" style="{font}">Less</text>')
    for level in range(5):
        extra.append(
            f'<rect x="{squares + STEP * level}" y="141" width="12" height="12" rx="2" ry="2" '
            f'style="fill:var(--c{level})"/>'
        )
    extra.append(f'<text x="{right}" y="150" text-anchor="end" style="{font}">More</text>')

    if '<rect class="s ' not in svg or not svg.rstrip().endswith("</svg>"):
        raise RuntimeError("unexpected snk output")
    end = svg.rindex("</svg>")
    svg = svg[:end] + "".join(extra) + svg[end:]  # labels go last, so they stay on top of the snake

    head = re.search(r'viewBox="(-?[\d.]+) (-?[\d.]+) ([\d.]+) ([\d.]+)" width="[\d.]+" height="[\d.]+"', svg)
    if not head:
        raise RuntimeError("snake viewBox not found in snk output")
    x, y, w, h = (float(g) for g in head.groups())
    new_head = (f'viewBox="{x - GRID_MARGIN:g} {y:g} {w + GRID_MARGIN:g} {h:g}" '
                f'width="{w + GRID_MARGIN:g}" height="{h:g}"')
    svg = svg.replace(head.group(0), new_head, 1)

    durations = re.findall(r"\d+ms", svg)
    if not durations:
        raise RuntimeError("no animation durations found in snk output")
    return re.sub(r"(\d+)ms", lambda m: f"{round(int(m.group(1)) * SLOWDOWN)}ms", svg)


def main():
    grid, total = read_grid()
    for theme in ("light", "dark"):
        path = os.path.join(OUT, f"snake-{theme}.svg")
        with open(path, encoding="utf-8") as f:
            svg = f.read()
        with open(path, "w", encoding="utf-8") as f:
            f.write(decorate(svg, theme, grid, total))
        print("decorated", path)


if __name__ == "__main__":
    try:
        main()
    except Exception as exc:
        print("snake labels failed:", exc, file=sys.stderr)
        sys.exit(1)
