"""A tiny PDF writer: A4 pages of Helvetica text, links and QR codes drawn as vector squares.

Written to keep the serverless bundle small (a PDF library + Pillow + fontTools is ~26 MB). Text uses the PDF's
built-in Helvetica (WinAnsi), so anything outside Latin-1 must be transliterated by the caller.
"""
from __future__ import annotations

import zlib
from typing import List, Optional, Tuple

A4 = (595.28, 841.89)   # points
# Helvetica advance widths (1/1000 em) for code points 32..126, from the standard AFM metrics.
_W = [278, 278, 355, 556, 556, 889, 667, 191, 333, 333, 389, 584, 278, 333, 278, 278, 556, 556, 556, 556, 556, 556,
      556, 556, 556, 556, 278, 278, 584, 584, 584, 556, 1015, 667, 667, 722, 722, 667, 611, 778, 722, 278, 500, 667,
      556, 833, 722, 778, 667, 778, 722, 667, 611, 722, 667, 944, 667, 667, 611, 278, 278, 278, 469, 556, 333, 556,
      556, 500, 556, 556, 278, 556, 556, 222, 222, 500, 222, 833, 556, 556, 556, 556, 333, 500, 278, 556, 500, 722,
      500, 500, 500, 334, 260, 334, 584]
# Helvetica-Bold widths for 32..126
_WB = [278, 333, 474, 556, 556, 889, 722, 238, 333, 333, 389, 584, 278, 333, 278, 278, 556, 556, 556, 556, 556, 556,
       556, 556, 556, 556, 333, 333, 584, 584, 584, 611, 975, 722, 722, 722, 722, 667, 611, 778, 722, 278, 556, 722,
       611, 833, 722, 778, 667, 778, 722, 667, 611, 722, 667, 944, 667, 667, 611, 333, 278, 333, 584, 556, 333, 556,
       611, 556, 611, 556, 333, 611, 611, 278, 278, 556, 278, 889, 611, 611, 611, 611, 389, 556, 333, 611, 556, 778,
       556, 556, 500, 389, 280, 389, 584]
FONTS = {"F1": "Helvetica", "F2": "Helvetica-Bold", "F3": "Helvetica-Oblique"}


def text_width(text: str, size: float, bold: bool = False) -> float:
    table = _WB if bold else _W
    return sum(table[ord(c) - 32] if 32 <= ord(c) <= 126 else 556 for c in text) * size / 1000


def wrap(text: str, size: float, width: float, bold: bool = False) -> List[str]:
    lines: List[str] = []
    for para in (text or "").split("\n"):
        cur = ""
        for word in para.split(" "):
            trial = f"{cur} {word}".strip()
            if text_width(trial, size, bold) <= width or not cur:
                cur = trial
            else:
                lines.append(cur)
                cur = word
        lines.append(cur)
    return lines


def _esc(text: str) -> str:
    return text.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")


class Page:
    def __init__(self) -> None:
        self.ops: List[str] = []
        self.links: List[Tuple[float, float, float, float, str]] = []

    def text(self, x: float, y: float, text: str, size: float = 11, font: str = "F1",
             rgb: Tuple[float, float, float] = (0, 0, 0)) -> None:
        """(x, y) = baseline, measured from the top-left like a screen."""
        r, g, b = rgb
        self.ops.append(f"{r:.3f} {g:.3f} {b:.3f} rg BT /{font} {size:.2f} Tf {x:.2f} {A4[1] - y:.2f} Td "
                        f"({_esc(text)}) Tj ET")

    def link(self, x: float, y: float, w: float, h: float, url: str) -> None:
        self.links.append((x, A4[1] - y - h, x + w, A4[1] - y, url))

    def qr(self, x: float, y: float, size: float, url: str) -> None:
        import segno
        matrix = segno.make(url, error="m").matrix
        n = len(matrix)
        cell = size / (n + 2)
        self.ops.append("0 0 0 rg")
        for row_i, row in enumerate(matrix):
            for col_i, dark in enumerate(row):
                if dark:
                    px = x + (col_i + 1) * cell
                    py = A4[1] - (y + (row_i + 2) * cell)
                    self.ops.append(f"{px:.2f} {py:.2f} {cell:.2f} {cell:.2f} re")
        self.ops.append("f")
        self.link(x, y, size, size, url)


class Document:
    def __init__(self, title: str = "") -> None:
        self.title = title
        self.pages: List[Page] = []

    def page(self) -> Page:
        p = Page()
        self.pages.append(p)
        return p

    def output(self) -> bytes:
        objs: List[Optional[bytes]] = [None, None]   # 1 = catalog, 2 = pages tree
        font_ids = {}
        for name, base in FONTS.items():
            objs.append(f"<< /Type /Font /Subtype /Type1 /BaseFont /{base} /Encoding /WinAnsiEncoding >>".encode())
            font_ids[name] = len(objs)
        fonts = " ".join(f"/{k} {v} 0 R" for k, v in font_ids.items())
        kids = []
        for p in self.pages or [Page()]:
            stream = zlib.compress("\n".join(p.ops).encode("latin-1", "replace"))
            objs.append(b"<< /Length %d /Filter /FlateDecode >>\nstream\n" % len(stream) + stream + b"\nendstream")
            content = len(objs)
            annots = []
            for x1, y1, x2, y2, url in p.links:
                objs.append(f"<< /Type /Annot /Subtype /Link /Rect [{x1:.2f} {y1:.2f} {x2:.2f} {y2:.2f}] /Border [0 0 0] "
                            f"/A << /S /URI /URI ({_esc(url)}) >> >>".encode("latin-1", "replace"))
                annots.append(f"{len(objs)} 0 R")
            objs.append(f"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 {A4[0]} {A4[1]}] "
                        f"/Resources << /Font << {fonts} >> >> /Contents {content} 0 R "
                        f"/Annots [{' '.join(annots)}] >>".encode())
            kids.append(f"{len(objs)} 0 R")
        objs[0] = b"<< /Type /Catalog /Pages 2 0 R >>"
        objs[1] = f"<< /Type /Pages /Kids [{' '.join(kids)}] /Count {len(kids)} >>".encode()
        objs.append(f"<< /Title ({_esc(self.title)}) /Producer (Haqdar AI) >>".encode("latin-1", "replace"))
        info = len(objs)
        out = bytearray(b"%PDF-1.4\n%\xe2\xe3\xcf\xd3\n")
        offsets = []
        for i, body in enumerate(objs, start=1):
            offsets.append(len(out))
            out += f"{i} 0 obj\n".encode() + body + b"\nendobj\n"
        xref = len(out)
        out += f"xref\n0 {len(objs) + 1}\n0000000000 65535 f \n".encode()
        out += b"".join(f"{o:010d} 00000 n \n".encode() for o in offsets)
        out += f"trailer\n<< /Size {len(objs) + 1} /Root 1 0 R /Info {info} 0 R >>\nstartxref\n{xref}\n%%EOF\n".encode()
        return bytes(out)
