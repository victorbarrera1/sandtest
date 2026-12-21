"""Render docs/demo.gif by running the real sandtest on a small demo project.

Usage:  pip install pillow && python scripts/demo_gif.py

The demo project has five tests. Four of them quietly depend on the machine they run on:
one downloads from pypi.org, one formats a time in local time, one reads an API key from
the environment and one commits with git. sandtest finds all four. Needs network access
(to pypi.org) and a git identity in your global config, like any developer machine.
"""

from __future__ import annotations

import os
import subprocess
import sys
import tempfile
import textwrap
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parent.parent
DEMO = ["sandtest", "sandtest --only env --format markdown"]

FILES = {
    "pyproject.toml": "[tool.pytest.ini_options]\ntestpaths = ['tests']\n",
    "tests/test_cart.py": """
        def test_total():
            assert round(19.99 * 3, 2) == 59.97
    """,
    "tests/test_receipt.py": """
        from datetime import datetime

        def receipt_time(ts):
            return datetime.fromtimestamp(ts).strftime("%H:%M")

        def test_receipt_time():
            assert receipt_time(1767268800) == "12:00"
    """,
    "tests/test_payments.py": """
        import os

        def test_payment_client_config():
            assert os.environ["STRIPE_API_KEY"].startswith("sk_test_")
    """,
    "tests/test_release.py": """
        import subprocess

        def test_tags_release(tmp_path):
            run = lambda *a: subprocess.run(["git", *a], cwd=tmp_path, capture_output=True, text=True)
            run("init", "-q")
            (tmp_path / "VERSION").write_text("1.0.0")
            run("add", "VERSION")
            assert run("commit", "-qm", "release 1.0.0").returncode == 0, "commit failed"
    """,
    "tests/test_versions.py": """
        import json, urllib.request

        def test_pinned_pip_still_published():
            with urllib.request.urlopen("https://pypi.org/pypi/pip/json", timeout=10) as r:
                assert "24.0" in json.load(r)["releases"]
    """,
}

WIDTH, HEIGHT = 1100, 680
MARGIN, LINE, SIZE = 22, 23, 16
BG, FG, PROMPT, GREY = (24, 26, 33), (230, 232, 238), (126, 211, 133), (140, 146, 160)
RED, GREEN, BLUE = (240, 113, 120), (126, 211, 133), (130, 170, 255)
FONTS = [
    "/usr/share/fonts/truetype/dejavu/DejaVuSansMono.ttf",
    "/Library/Fonts/Menlo.ttc",
    "C:/Windows/Fonts/consola.ttf",
]


def font() -> ImageFont.FreeTypeFont:
    for path in FONTS:
        if Path(path).exists():
            return ImageFont.truetype(path, SIZE)
    return ImageFont.load_default()


def build(project: Path) -> None:
    for rel, text in FILES.items():
        path = project / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(textwrap.dedent(text).lstrip(), encoding="utf-8")


def run(project: Path, command: str) -> list[str]:
    args = [sys.executable, "-m", "sandtest", "-q", *command.split()[1:]]
    env = {**os.environ, "NO_COLOR": "1", "STRIPE_API_KEY": "sk_test_demo", "TZ": "UTC"}
    env["PYTHONPATH"] = str(ROOT / "src")
    # Commit signing can depend on a local agent outside the network namespace; keep the demo about the tests.
    env.update({"GIT_CONFIG_COUNT": "1", "GIT_CONFIG_KEY_0": "commit.gpgsign", "GIT_CONFIG_VALUE_0": "false"})
    out = subprocess.run(args, cwd=project, capture_output=True, text=True, env=env, encoding="utf-8")
    lines = out.stdout.rstrip("\n").splitlines()
    return [line.replace(sys.executable, "python") for line in lines]


def color(line: str) -> tuple[int, int, int]:
    s = line.strip()
    if "✗" in s:
        return RED
    if "✓" in s:
        return GREEN
    if s.startswith(("Breaks", "## ", "- **")):
        return BLUE
    if line.startswith("  ") and "::" in s:
        return FG
    if s.startswith("sandtest "):
        return GREY
    return FG


def frame(lines, fnt, cursor: bool) -> Image.Image:
    img = Image.new("RGB", (WIDTH, HEIGHT), BG)
    draw = ImageDraw.Draw(img)
    for i, c in enumerate([(255, 95, 86), (255, 189, 46), (39, 201, 63)]):
        draw.ellipse((MARGIN + i * 22, 12, MARGIN + i * 22 + 12, 24), fill=c)
    visible = lines[-((HEIGHT - 50) // LINE) :]
    y = 44
    for text, col in visible:
        if text.startswith("$ "):
            draw.text((MARGIN, y), "$", font=fnt, fill=PROMPT)
            draw.text((MARGIN + 20, y), text[2:], font=fnt, fill=FG)
        elif "::" in text and "  " in text.strip():
            test, why = text.strip().split("  ", 1)
            draw.text((MARGIN + 20, y), test, font=fnt, fill=FG)
            draw.text((MARGIN + 20 + fnt.getlength(test + "  "), y), why.strip(), font=fnt, fill=GREY)
        else:
            draw.text((MARGIN, y), text, font=fnt, fill=col)
        y += LINE
    if cursor and visible:
        last = visible[-1][0]
        x = MARGIN + (fnt.getlength(last[2:]) + 20 if last.startswith("$ ") else 0)
        draw.rectangle((x + 2, y - LINE + 3, x + 11, y - 3), fill=GREY)
    return img


def main(commands: list[str]) -> None:
    fnt = font()
    frames, durations, screen = [], [], []

    def add(cursor: bool, ms: int) -> None:
        frames.append(frame(screen, fnt, cursor))
        durations.append(ms)

    with tempfile.TemporaryDirectory() as tmp:
        project = Path(tmp) / "shop"
        build(project)
        for command in commands:
            output = run(project, command)
            screen.append(("$ ", FG))
            add(True, 500)
            for i in range(2, len(command) + 1, 2):
                screen[-1] = ("$ " + command[:i], FG)
                add(True, 45)
            screen[-1] = ("$ " + command, FG)
            add(True, 500)
            for line in output:
                screen.append((line, color(line)))
                add(False, 70)
            screen.append(("", FG))
            add(False, 4200)
            screen.clear()
    screen.append(("$ ", FG))
    add(True, 1200)
    target = ROOT / "docs" / "demo.gif"
    target.parent.mkdir(exist_ok=True)
    pal = [f.quantize(colors=32, method=Image.Quantize.MEDIANCUT) for f in frames]
    pal[0].save(target, save_all=True, append_images=pal[1:], duration=durations, loop=0, optimize=True)
    print(f"{target} ({target.stat().st_size // 1024} KB, {len(frames)} frames)")


if __name__ == "__main__":
    main(sys.argv[1:] or DEMO)
