"""Vision fallback: find where to tap when the UIAutomator tree has no usable node
(custom views, canvas, WebView content).

A locator is any callable ``fn(png_bytes, target_text) -> (x, y) | None``. If it also
has ``list_targets(png_bytes) -> [(label, x, y), ...]`` the explorer can use it on
screens whose tree is empty.

Two backends, both optional (nothing here is imported unless you ask for it):
  * OcrLocator          - Tesseract OCR. Local, deterministic, no LLM.
  * OllamaVisionLocator - a local vision-language model served by Ollama.
"""
from __future__ import annotations

import base64
import json
import re
import struct
import urllib.request
from typing import Callable, Optional


def png_size(png: bytes) -> tuple[int, int]:
    """(width, height) read from the PNG header, no imaging library needed."""
    if png[:8] != b"\x89PNG\r\n\x1a\n":
        raise ValueError("not a PNG")
    return struct.unpack(">II", png[16:24])


def _norm(s: str) -> str:
    return re.sub(r"[^a-z0-9]+", " ", s.lower()).strip()


# ---------------------------------------------------------------- OCR
def tesseract_lines(png: bytes) -> list[tuple[str, int, int, int, int]]:
    """Default OCR: Tesseract via pytesseract. Returns (text, left, top, width, height) per line."""
    import io
    import pytesseract
    from PIL import Image
    img = Image.open(io.BytesIO(png))
    d = pytesseract.image_to_data(img, output_type=pytesseract.Output.DICT)
    lines: dict[tuple, list] = {}
    for i, word in enumerate(d["text"]):
        if not word.strip() or float(d["conf"][i]) < 40:
            continue
        key = (d["block_num"][i], d["par_num"][i], d["line_num"][i])
        lines.setdefault(key, []).append(
            (word, d["left"][i], d["top"][i], d["width"][i], d["height"][i]))
    out = []
    for words in lines.values():
        l = min(w[1] for w in words)
        t = min(w[2] for w in words)
        r = max(w[1] + w[3] for w in words)
        b = max(w[2] + w[4] for w in words)
        out.append((" ".join(w[0] for w in words), l, t, r - l, b - t))
    return out


class OcrLocator:
    def __init__(self, ocr_fn: Callable[[bytes], list] = tesseract_lines):
        self.ocr_fn = ocr_fn

    def __call__(self, png: bytes, target: str) -> Optional[tuple[int, int]]:
        want = _norm(target)
        best = None
        for text, l, t, w, h in self.ocr_fn(png):
            have = _norm(text)
            if not have:
                continue
            if have == want:                                   # exact line match wins
                return l + w // 2, t + h // 2
            if want in have and best is None:                  # else first partial match
                best = (l + w // 2, t + h // 2)
        return best

    def list_targets(self, png: bytes) -> list[tuple[str, int, int]]:
        found = [(text, l + w // 2, t + h // 2) for text, l, t, w, h in self.ocr_fn(png) if text.strip()]
        return sorted(found, key=lambda x: (x[2], x[1]))      # top-to-bottom: repeatable


# ---------------------------------------------------------------- VLM (Ollama)
class OllamaVisionLocator:
    """Ask a local vision-language model (e.g. qwen2.5vl) for pixel coordinates."""

    def __init__(self, model: str = "qwen2.5vl:3b", host: str = "http://localhost:11434",
                 opener: Callable = urllib.request.urlopen, timeout: float = 120):
        self.model, self.host, self._open, self.timeout = model, host.rstrip("/"), opener, timeout

    def _ask(self, png: bytes, prompt: str) -> str:
        body = json.dumps({"model": self.model, "prompt": prompt, "stream": False,
                           "images": [base64.b64encode(png).decode()],
                           "options": {"temperature": 0}}).encode()
        req = urllib.request.Request(self.host + "/api/generate", data=body,
                                     headers={"Content-Type": "application/json"})
        with self._open(req, timeout=self.timeout) as resp:
            return json.loads(resp.read().decode())["response"]

    @staticmethod
    def _json(text: str):
        m = re.search(r"[\[{].*[\]}]", text, re.S)
        if not m:
            return None
        try:
            return json.loads(m.group(0))
        except ValueError:
            return None

    def __call__(self, png: bytes, target: str) -> Optional[tuple[int, int]]:
        w, h = png_size(png)
        data = self._json(self._ask(
            png, f"This Android screenshot is {w}x{h} pixels. Find the UI element "
                 f"labelled or described as \"{target}\". Reply with only JSON "
                 '{"x": <int>, "y": <int>} giving the center in pixels, or {"found": false}.'))
        if not isinstance(data, dict) or "x" not in data or "y" not in data:
            return None
        x, y = int(data["x"]), int(data["y"])
        return (x, y) if 0 <= x < w and 0 <= y < h else None        # reject nonsense

    def list_targets(self, png: bytes) -> list[tuple[str, int, int]]:
        w, h = png_size(png)
        data = self._json(self._ask(
            png, f"This Android screenshot is {w}x{h} pixels. List every tappable button or "
                 'link. Reply with only a JSON array like [{"label": "Login", "x": 540, "y": 900}] '
                 "with centers in pixels."))
        out = []
        for it in data if isinstance(data, list) else []:
            try:
                x, y = int(it["x"]), int(it["y"])
            except (KeyError, TypeError, ValueError):
                continue
            if 0 <= x < w and 0 <= y < h:
                out.append((str(it.get("label", "")), x, y))
        return sorted(out, key=lambda t: (t[2], t[1]))


def make_locator(spec: str):
    """'ocr' or 'ollama[:model]' -> locator."""
    kind, _, arg = spec.partition(":")
    if kind == "ocr":
        return OcrLocator()
    if kind == "ollama":
        return OllamaVisionLocator(arg) if arg else OllamaVisionLocator()
    raise ValueError(f"unknown vision backend {spec!r}; use 'ocr' or 'ollama[:model]'")
