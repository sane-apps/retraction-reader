#!/usr/bin/env python3
"""Draw examples/audit-16609730.live-run.txt as a terminal-style PNG (media/results-card.png). Needs Pillow."""
import sys
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parent.parent
src = Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT / "examples/audit-16609730.live-run.txt"
lines = ["$ python3 -m retraction_reader --audit-retracted 16609730 --mode both --live --fill-missing 10", ""]
lines += src.read_text().rstrip().splitlines()
lines += ["", "First long-context call reported on 10 of 60 papers, then stopped; 6 follow-up calls",
          "(each again with all 60 papers, 852K tokens) asked for the rest. The retriever never",
          "showed the model 45 of the 112 citing paragraphs. Scored against PubMed Central's citation tags."]
font = ImageFont.truetype("/System/Library/Fonts/Menlo.ttc", 22)
bold = ImageFont.truetype("/System/Library/Fonts/Menlo.ttc", 22, index=1)
lh, pad, bar = 32, 36, 44
w = int(max(font.getlength(x) for x in lines)) + 2 * pad
h = bar + pad + lh * len(lines) + pad
img = Image.new("RGB", (w, h), (15, 17, 21))
d = ImageDraw.Draw(img)
d.rectangle([0, 0, w, bar], fill=(32, 36, 44))
for i, c in enumerate([(255, 95, 86), (255, 189, 46), (39, 201, 63)]):
    d.ellipse([18 + i * 26, 14, 34 + i * 26, 30], fill=c)
y = bar + pad
for n, line in enumerate(lines):
    color, f = (232, 232, 232), font
    if n == 0:
        color = (126, 226, 168)
    elif line.startswith("Retraction Reader"):
        f = bold
    elif "Citing paragraphs found" in line:
        color, f = (255, 214, 102), bold
    elif n >= len(lines) - 3:
        color = (150, 158, 170)
    d.text((pad, y), line, font=f, fill=color)
    y += lh
out = ROOT / "media/results-card.png"
out.parent.mkdir(exist_ok=True)
img.save(out)
print(out, img.size)
