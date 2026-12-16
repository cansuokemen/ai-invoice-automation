"""Record the running pipeline and render it as a terminal-style GIF.

Runs the demo for real against `docker compose up` (n8n + extractor): drops two
invoices into files/inbox/, waits for n8n to route them, then shows the results.
Every line in the GIF is real command output; only the waiting is shortened, and
the real elapsed time is printed.

Needs: the pipeline running, Pillow (pip install -r requirements-dev.txt),
and the Menlo font (macOS).

Usage:
    python scripts/make_demo_gif.py            # writes docs/demo.gif
"""

import json
import shutil
import time
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parent.parent
FILES = ROOT / "files"
OUT = ROOT / "docs" / "demo.gif"
DEMO = ["invoice-04.pdf", "invoice-10-bad-total.pdf"]
TIMEOUT_S = 90

# Look
W, H, PAD, LINE = 960, 470, 22, 22
BG, BAR, FG, DIM, PROMPT, OK, WARN = "#16181d", "#24272e", "#e6e6e6", "#8a8f98", "#7aa2f7", "#9ece6a", "#ff9e64"
FONT = ImageFont.truetype("/System/Library/Fonts/Menlo.ttc", 15)
FONT_B = ImageFont.truetype("/System/Library/Fonts/Menlo.ttc", 15, index=1)


def ls(folder: str) -> list[str]:
    return sorted(p.name for p in (FILES / folder).iterdir() if not p.name.startswith("."))


def clear() -> None:
    for folder in ("inbox", "approved", "review"):
        for name in ls(folder):
            (FILES / folder / name).unlink()


def record() -> list[tuple[str, str, str]]:
    """Run the demo; return lines as (kind, text, colour) in the order they appeared."""
    clear()
    lines: list[tuple[str, str, str]] = []

    def cmd(text: str) -> None:
        lines.append(("cmd", text, FG))

    def out(text: str, colour: str = FG) -> None:
        lines.append(("out", text, colour))

    cmd("ls files/inbox files/approved files/review")
    for folder in ("inbox", "approved", "review"):
        out(f"files/{folder}/: {'  '.join(ls(folder)) or '(empty)'}", DIM)

    cmd("cp " + " ".join(f"samples/{n}" for n in DEMO) + " files/inbox/")
    start = time.monotonic()
    for name in DEMO:
        shutil.copy(ROOT / "samples" / name, FILES / "inbox" / name)

    want = {f"{n}.json" for n in DEMO}
    while set(ls("approved")) | set(ls("review")) < want:
        if time.monotonic() - start > TIMEOUT_S:
            raise SystemExit("pipeline did not answer in time: is `docker compose up` running?")
        time.sleep(0.2)
    out(f"# n8n picked them up, called the extractor and routed them ({time.monotonic() - start:.1f} s)", DIM)

    cmd("ls files/approved files/review")
    out("files/approved/: " + "  ".join(ls("approved")), OK)
    out("files/review/:   " + "  ".join(ls("review")), WARN)

    for folder in ("review", "approved"):
        name = ls(folder)[0]
        data = json.loads((FILES / folder / name).read_text())
        out(f"# files/{folder}/{name}", DIM)
        out(f"  {data['vendor_name']}  #{data['invoice_number']}  {data['invoice_date']}", FG)
        out(f"  subtotal {data['subtotal']}  vat {data['vat_amount']}  total {data['total']} {data['currency']}", FG)
        flag = f"  needs_review: {str(data['needs_review']).lower()}"
        out(flag + (f"  ({data['review_reason']})" if data["review_reason"] else ""), WARN if data["needs_review"] else OK)
    clear()
    return lines


def frame(shown: list[tuple[str, str, str]], cursor: bool) -> Image.Image:
    img = Image.new("RGB", (W, H), BG)
    d = ImageDraw.Draw(img)
    d.rectangle([0, 0, W, 34], fill=BAR)
    for i, c in enumerate(("#ff5f56", "#ffbd2e", "#27c93f")):
        d.ellipse([16 + i * 22, 11, 28 + i * 22, 23], fill=c)
    d.text((W // 2, 17), "ai-invoice-automation: inbox → n8n → approved / review", fill=DIM, font=FONT, anchor="mm")
    y = 34 + PAD
    for i, (kind, text, colour) in enumerate(shown):
        x = PAD
        if kind == "cmd":
            d.text((x, y), "$ ", fill=PROMPT, font=FONT_B)
            x += d.textlength("$ ", font=FONT_B)
        d.text((x, y), text, fill=colour, font=FONT_B if kind == "cmd" else FONT)
        if cursor and i == len(shown) - 1:
            cx = x + d.textlength(text, font=FONT_B if kind == "cmd" else FONT) + 2
            d.rectangle([cx, y + 2, cx + 8, y + 17], fill=FG)
        y += LINE + (6 if kind == "out" and i + 1 < len(shown) and shown[i + 1][0] == "cmd" else 0)
    return img


def render(lines: list[tuple[str, str, str]]) -> None:
    frames, durations = [], []
    shown: list[tuple[str, str, str]] = []
    for kind, text, colour in lines:
        if kind == "cmd":  # type the command
            for n in range(0, len(text) + 1, 3):
                frames.append(frame(shown + [(kind, text[:n], colour)], True))
                durations.append(35)
            shown.append((kind, text, colour))
            durations[-1] = 400
        else:
            shown.append((kind, text, colour))
            frames.append(frame(shown, False))
            durations.append(1200 if "picked them up" in text else 220)
    durations[-1] = 4000
    OUT.parent.mkdir(exist_ok=True)
    frames[0].save(OUT, save_all=True, append_images=frames[1:], duration=durations, loop=0, optimize=True)
    print(f"{len(frames)} frames -> {OUT} ({OUT.stat().st_size // 1024} KB)")


if __name__ == "__main__":
    render(record())
