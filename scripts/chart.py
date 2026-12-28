"""Render a Sunday-based calendar with the profile's original outlined lettering."""

import json
import math
import re
from datetime import date, timedelta
from pathlib import Path

LETTERING = json.loads(Path(__file__).with_name("lettering.json").read_text())
MONTHS = [
    "Jan",
    "Feb",
    "Mar",
    "Apr",
    "May",
    "Jun",
    "Jul",
    "Aug",
    "Sep",
    "Oct",
    "Nov",
    "Dec",
]
INK = "#f3f8ff"
MUTED = "#c3cfec"
COLORS = [
    "#529fff",
    "#459bff",
    "#36b6fd",
    "#24d0e7",
    "#2ee6c8",
    "#67f4ac",
    "#9bff8f",
    "#c1fd77",
    "#eafa6e",
]


def period(first, last):
    start = f"{MONTHS[first.month - 1]} {first.day}"
    if first == last:
        return start
    end = (
        str(last.day)
        if first.month == last.month
        else f"{MONTHS[last.month - 1]} {last.day}"
    )
    return f"{start}–{end}"


def count(value):
    if type(value) is not int or value < 0:
        raise ValueError("Invalid counter")
    return value


def plural(value, label):
    return label if value == 1 else label + "s"


class Activity:
    def __init__(self, today, calendar, repos):
        self.today = today
        self.repos = count(repos)
        first = date(today.year, 1, 1)
        self.origin = first - timedelta(days=first.isoweekday() % 7)
        self.weeks = [0] * (self.index(date(today.year, 12, 31)) + 1)
        self.active = 0
        expected = first
        for week in calendar["weeks"]:
            for entry in week["contributionDays"]:
                current = date.fromisoformat(entry["date"])
                if current != expected or current > today:
                    raise ValueError("Unexpected or missing calendar date")
                value = count(entry["contributionCount"])
                self.weeks[self.index(current)] += value
                self.active += int(value > 0)
                expected += timedelta(days=1)
        self.total = sum(self.weeks)
        if expected != today + timedelta(days=1) or self.total != count(
            calendar["totalContributions"]
        ):
            raise ValueError("Incomplete contribution calendar")
        self.peak = max(self.weeks)
        self.best = self.weeks.index(self.peak)
        sunday = self.origin + timedelta(weeks=self.best)
        self.dates = period(max(first, sunday), min(today, sunday + timedelta(days=6)))
        self.summary = (
            f"{self.total:,} GitHub {plural(self.total, 'contribution')} on "
            f"{self.active} active {plural(self.active, 'day')} in {today.year}. "
            f"{self.repos:,} public {'repository' if self.repos == 1 else 'repositories'}."
        )
        if self.peak:
            self.summary += f" Peak week: {self.peak:,} {plural(self.peak, 'contribution')}, {self.dates}."

    def index(self, day):
        return (day - self.origin).days // 7


class Canvas:
    def __init__(self, width, height, summary):
        self.parts = [
            (
                f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" '
                f'viewBox="0 0 {width} {height}" role="img" aria-labelledby="summary">'
                f'<title id="summary">{summary}</title>'
            ),
            # The embedded SVG inherits the color scheme of GitHub's page.
            '<style>@media (prefers-color-scheme: dark) { #panel { fill: #0c1224; } }</style>',
            f'<rect id="panel" width="{width}" height="{height}" rx="10" fill="#111a39"/>',
        ]

    def rect(self, x, y, width, height, color, radius=0):
        self.parts.append(
            f'<rect x="{x:.2f}" y="{y:.2f}" width="{width:.2f}" '
            f'height="{height:.2f}" rx="{radius}" fill="{color}"/>'
        )

    def text(
        self,
        words,
        x,
        y,
        size,
        face="normal",
        color=INK,
        align="start",
        spacing=0,
        limit=None,
    ):
        # Whole words retain kerning. Tabular digits are combined at render time.
        font = LETTERING[face]
        scale = size / font["em"]
        position = 0.0
        paths = []
        for word in words if isinstance(words, list) else [words]:
            for key in [word] if word in font else word:
                advance, path = font[key]
                paths.append(
                    f'<g transform="translate({round(position)} 0)">{path}</g>'
                )
                position += advance + spacing / scale
        width = position * scale - spacing
        if limit and width > limit:
            scale *= limit / width
            width = limit
        x -= width * {"start": 0, "center": 0.5, "end": 1}[align]
        self.parts.append(
            f'<g fill="{color}" transform="translate({x:.2f} {y}) '
            f'scale({scale:.7f} -{scale:.7f})">{"".join(paths)}</g>'
        )

    def bar(self, x, y, step, value, peak, height):
        if not value:
            self.rect(x - step * 0.3, y - 0.6, step * 0.6, 1.2, "#7381a1", 0.6)
            return
        h = value / peak * height
        if h < 3.2:
            self.rect(x - step * 0.34, y - 3.2, step * 0.68, 3.2, "#57acf9", 0.5)
        left, width = x - step * 0.345, step * 0.69
        self.rect(
            left,
            y - h if h > 0.5 else y - 1,
            width,
            h if h > 0.5 else 1,
            "#36dacc",
            0.6,
        )
        for offset in range(0, math.ceil(h), 5):
            segment = min(h - offset, 5)
            color = COLORS[int(offset / height * len(COLORS))]
            self.rect(left, y - offset - segment, width, segment, color)
            if offset:
                self.rect(left, y - offset - 0.8, width, 0.94, "#101934")


def render(data, size):
    def pick(small, medium, wide):
        return {"small": small, "medium": medium, "wide": wide}[size]

    small = size == "small"
    w, h, margin = pick((340, 225, 16), (630, 180, 22), (846, 186, 27))
    svg = Canvas(w, h, data.summary)
    step = (w - 2 * margin) / len(data.weeks)

    def center(i):
        return margin + step * (i + 0.5)

    y = h - 32
    height = pick(72, 96, 114)
    peak_x = center(data.best)
    # Move the annotation above the series when tall bars would cross the text.
    crowded = peak_x < pick(200, 460, 585) or any(
        value * height > data.peak * (height - 25)
        for i, value in enumerate(data.weeks)
        if 0 < peak_x - center(i) < 155
    )
    if not small and any(
        value * height > data.peak * (y - pick(0, 106, 114))
        for i, value in enumerate(data.weeks)
        if center(i) < pick(0, 340, 415)
    ):
        crowded = True
    if crowded:
        height = pick(64, 42, 40)

    for i, value in enumerate(data.weeks):
        svg.bar(center(i), y, step, value, data.peak, height)
    for month, title in enumerate(MONTHS, 1):
        if small and month % 2 == 0:
            continue
        day = date(data.today.year, month, 1)
        sunday = day + timedelta(days=(7 - day.isoweekday()) % 7)
        x = max(center(data.index(sunday)), margin + step * 1.55 if small else margin)
        svg.text(title, x, h - 10, pick(13.8, 13, 13.5), "mono", MUTED, "center")

    if data.peak:
        x, baseline = w - margin, pick(98, 52, 55)
        if not crowded:
            x, baseline = peak_x - 17, y - height - 6
            svg.parts.append(
                f'<path d="M{peak_x:.2f} {baseline + 2}v-8h-12" fill="none" '
                'stroke="#b7d5f5" stroke-width="1.15" stroke-linecap="round"/>'
            )
        number = f"{data.peak:,}"
        peak_size = pick(16, 15, 17)
        gap = max(35, min(66, len(number) * peak_size * 0.6 + 6))
        svg.text(number, x, baseline, peak_size, "mono", "#eafa6e", "end", limit=60)
        svg.text("Peak week", x - gap, baseline, pick(14, 13, 15), "strong", INK, "end")
        svg.text(
            re.findall(r"[A-Za-z]+|.", data.dates),
            x,
            baseline + 17,
            pick(13, 12.8, 12.8),
            "mono",
            MUTED,
            "end",
        )

    svg.text(
        f"{data.total:,}",
        margin - 2,
        pick(51, 70, 75),
        pick(49, 60, 70),
        "bold",
        spacing=pick(-2, -2.35, -2.35),
        limit=pick(155, 168, 223),
    )
    label = plural(data.total, "contribution")
    year = str(data.today.year)
    if small:
        svg.text(label, margin, 71, 14, "normal", MUTED)
        svg.text(year, margin, 111, 13, "mono", MUTED)
    else:
        svg.text(
            [label + " in ", year],
            margin,
            pick(0, 96, 104),
            pick(0, 15, 17),
            "normal",
            MUTED,
        )

    x = pick(180, 204, 268)
    stats = [
        (data.active, plural(data.active, "active day")),
        (data.repos, plural(data.repos, "public repo")),
    ]
    column = (
        pick(36, 37, 44) if max(data.active, data.repos) < 100 else pick(49, 51, 60)
    )
    for i, (value, label) in enumerate(stats):
        baseline = pick(33, 55, 55) + i * pick(28, 35, 35)
        svg.text(
            f"{value:,}",
            x,
            baseline,
            pick(23, 24, 28),
            "grotesk",
            "#eafa6e" if small else "#a2fcb0",
            spacing=-0.6 if small else -0.5,
            limit=column - 5,
        )
        svg.text(label, x + column, baseline - (1 if small else 2), pick(14, 14, 16))
    return "\n".join(svg.parts) + "\n</svg>\n"
