"""Local input adapters; reading a saved webpage never fetches its resources."""
import platform
import shutil
import subprocess
import tempfile
from html.parser import HTMLParser
from pathlib import Path


class PageText(HTMLParser):
    def __init__(self):
        super().__init__()
        self.parts = []
        self.hidden = 0

    def handle_starttag(self, tag, attrs):
        if tag in ("script", "style", "head", "noscript"):
            self.hidden += 1
        if not self.hidden:
            if tag in ("h1", "h2", "h3"):
                self.parts.append("\n## ")
            elif tag in ("p", "div", "li", "br", "section"):
                self.parts.append("\n")

    def handle_endtag(self, tag):
        if tag in ("script", "style", "head", "noscript"):
            self.hidden = max(0, self.hidden - 1)
        if tag in ("h1", "h2", "h3", "p", "li"):
            self.parts.append("\n")

    def handle_data(self, text):
        if not self.hidden:
            self.parts.append(text)


def webpage_text(raw):
    page = PageText()
    page.feed(raw.decode("utf-8-sig", errors="replace"))
    page.close()
    return "\n".join(" ".join(line.split()) for line in "".join(page.parts).splitlines() if line.strip())


def image_text(raw, suffix):
    with tempfile.NamedTemporaryFile(suffix=suffix) as img:
        img.write(raw)
        img.flush()
        if shutil.which("tesseract"):
            cmd = ["tesseract", img.name, "stdout"]
        elif platform.system() == "Darwin" and shutil.which("swift"):
            cmd = ["swift", str(Path(__file__).with_name("recognize.swift")), img.name]
        else:
            raise ValueError("Image import requires local Tesseract, or the Swift command-line tools on macOS.")
        result = subprocess.run(cmd, capture_output=True, text=True, timeout=120)
        if result.returncode or not result.stdout.strip():
            raise ValueError("Could not read text from this image. Use a clearer photo or paste its text.")
        return result.stdout.strip()
