#!/usr/bin/env python3
"""Draw the four-panel scaling figures as vector PDF and SVG."""

from math import ceil, floor, log10
import subprocess

from paper_results import FIELDS, ROOT, SIZES, value

COLORS = (
    (0.10, 0.31, 0.58), (0.05, 0.49, 0.47), (0.68, 0.32, 0.15),
    (0.44, 0.30, 0.60), (0.28, 0.30, 0.32),
    (0.68, 0.22, 0.37), (0.32, 0.43, 0.13),
)
DASHES = ("[]", "[]", "[5 2]", "[1.2 2.5]", "[7 2 1 2]", "[3 2]", "[7 3]")
STYLES = {"Gust[RS]": 0, "Gust[HFC]": 0, "Gust[HFCRS]": 1, "WHIR": 2,
          "BaseFold[RS]": 3, "BaseFold[QA]": 3, "HyperFold[RS]": 4, "HyperFold[QA]": 4,
          "Brakedown": 5, "Quasar D3": 6}


class VectorPDF:
    def __init__(self, width, height):
        self.width, self.height = width, height
        self.ops = []

    def line(self, x, y, u, v, color=(0, 0, 0), width=0.6, dash="[]"):
        self.ops.append(f"{' '.join(map(str, color))} RG {width} w {dash} 0 d "
                        f"{x:.2f} {y:.2f} m {u:.2f} {v:.2f} l S")

    def label(self, x, y, caption, size=9, bold=False):
        escaped = caption.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")
        self.ops.append(f"0.11 0.14 0.17 rg BT /F{2 if bold else 1} {size} Tf "
                        f"{x:.2f} {y:.2f} Td ({escaped}) Tj ET")

    def point(self, x, y, index, color):
        r = 2.15
        self.ops.append(" ".join(map(str, color)) + " rg")
        if index % 3 == 0:
            self.ops.append(f"{x+r:.2f} {y:.2f} m {x:.2f} {y+r:.2f} l "
                            f"{x-r:.2f} {y:.2f} l {x:.2f} {y-r:.2f} l h f")
        elif index % 3 == 1:
            self.ops.append(f"{x-r:.2f} {y-r:.2f} {r*2:.2f} {r*2:.2f} re f")
        else:
            self.ops.append(f"{x:.2f} {y+r:.2f} m {x-r:.2f} {y-r:.2f} l "
                            f"{x+r:.2f} {y-r:.2f} l h f")

    def write(self, path):
        content = "\n".join(self.ops).encode("ascii")
        objects = [
            b"<< /Type /Catalog /Pages 2 0 R >>",
            b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
            (f"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 {self.width} {self.height}] "
             "/Resources << /Font << /F1 4 0 R /F2 5 0 R >> >> /Contents 6 0 R >>").encode(),
            b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>",
            b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica-Bold >>",
            f"<< /Length {len(content)} >>\nstream\n".encode() + content + b"\nendstream",
        ]
        layout = bytearray(b"%PDF-1.4\n")
        offsets = [0]
        for i, data in enumerate(objects, 1):
            offsets.append(len(layout))
            layout += f"{i} 0 obj\n".encode() + data + b"\nendobj\n"
        xref = len(layout)
        layout += f"xref\n0 {len(offsets)}\n0000000000 65535 f \n".encode()
        for offset in offsets[1:]:
            layout += f"{offset:010d} 00000 n \n".encode()
        layout += f"trailer\n<< /Size {len(offsets)} /Root 1 0 R >>\nstartxref\n{xref}\n%%EOF\n".encode()
        path.write_bytes(layout)


def panel(doc, x, y, title, rows, styles, metric, scale):
    width, height = 239, 110
    values = {(r["system"], r["bits"]): value(r, metric) / scale for r in rows
              if value(r, metric) is not None and value(r, metric) > 0}
    if not values:
        doc.label(x, y + height, title, 11, True)
        return
    lo = floor(log10(min(values.values())))
    hi = ceil(log10(max(values.values())))
    if hi == lo:
        hi += 1

    def ordinate(observation):
        return y + height * (log10(observation)-lo) / (hi-lo)

    def abscissa(bits):
        return x + 7 + (width-14) * (bits-SIZES[0]) / (SIZES[-1]-SIZES[0])

    doc.label(x, y + height + 12, title, 11, True)
    for tick in range(lo, hi+1):
        level = ordinate(10**tick)
        doc.line(x, level, x + width, level, (0.84, 0.86, 0.88))
        tag = f"{10**tick:g}"
        doc.label(x - 8 - len(tag)*4.1, level-3, tag, 8)
    doc.line(x, y, x, y+height)
    doc.line(x, y, x+width, y)
    for bits in SIZES:
        xpt = abscissa(bits)
        doc.line(xpt, y, xpt, y-4)
        doc.label(xpt-4.5, y-14, str(bits), 8)
    if y == 31:
        doc.label(x+width/2-16, y-28, "log2 N", 8)
    for system, index in styles:
        color = COLORS[index]
        previous = None
        for bits in SIZES:
            observation = values.get((system, bits))
            if observation is None:
                previous = None
                continue
            point = abscissa(bits), ordinate(observation)
            if previous is not None:
                doc.line(*previous, *point, color, 1.8 if system.startswith("Gust") else 1.15, DASHES[index])
            doc.point(*point, index, color)
            previous = point


def write_figures(rows):
    for field, systems in FIELDS.items():
        for rate in ("1/2", "1/4"):
            selected = [r for r in rows if r["field"] == field and r["initial_rate"] == rate
                        and r["status"] == "verified"]
            doc = VectorPDF(608, 366)
            styles = [(system, STYLES[system]) for system in systems
                      if any(r["system"] == system for r in selected)]
            doc.label(43, 345, f"{field}  |  Starting rate {rate}", 13, True)
            x = 43
            for system, index in styles:
                doc.line(x, 323, x+17, 323, COLORS[index], 1.55, DASHES[index])
                doc.point(x+8.5, 323, index, COLORS[index])
                doc.label(x+22, 320, system, 9)
                x += 36 + len(system)*5.4
            for (x, y), (title, key, scale) in zip(
                ((46, 179), (344, 179), (46, 31), (344, 31)),
                (("Commit (s)", "commit_ms", 1000), ("Open (s)", "open_ms", 1000),
                 ("Verify (ms)", "verify_32_ms", 1), ("Proof (KiB)", "total_kib", 1)),
                strict=True,
            ):
                panel(doc, x, y, title, selected, styles, key, scale)
            prefix = ROOT / "figures" / f"paper-{field.lower()}-r{rate[-1]}"
            pdf = prefix.with_suffix(".pdf")
            doc.write(pdf)
            subprocess.run(["pdftocairo", "-svg", str(pdf), str(prefix.with_suffix(".svg"))], check=True)
