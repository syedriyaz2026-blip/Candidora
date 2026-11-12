"""Paginated text reports shared by API domains, with no browser dependency."""

from __future__ import annotations

import textwrap
from html.parser import HTMLParser
from io import BytesIO

from pypdf import PdfWriter
from pypdf.generic import DecodedStreamObject, DictionaryObject, NameObject


class _HTMLText(HTMLParser):
    """Extract local text without loading remote resources."""

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.parts = []
        self.hidden = 0

    def handle_starttag(self, tag, attrs):
        if tag in {"script", "style"}:
            self.hidden += 1
        if not self.hidden and tag in {"br", "p", "div", "h1", "h2", "h3", "li", "tr"}:
            self.parts.append("\n")

    def handle_endtag(self, tag):
        if tag in {"script", "style"}:
            self.hidden = max(0, self.hidden - 1)
        if not self.hidden and tag in {"p", "div", "h1", "h2", "h3", "li", "tr"}:
            self.parts.append("\n")

    def handle_data(self, data):
        if not self.hidden:
            self.parts.append(data)


def _literal(text):
    # Preserve unsupported code points as visible escapes instead of dropping
    # them or writing invalid bytes to the built-in WinAnsi font.
    return text.encode("cp1252", errors="backslashreplace").hex()


def text_pdf(text: str, *, html: bool = False) -> bytes:
    """Render all text with wrapping and pagination. HTML stripping is opt-in."""
    if html:
        parser = _HTMLText()
        parser.feed(text)
        parser.close()
        text = "".join(parser.parts)
    text = text.replace("\r\n", "\n").replace("\r", "\n")
    text = text.encode("cp1252", errors="backslashreplace").decode("cp1252")
    lines = []
    for line in text.split("\n"):
        line = "".join(char for char in line.expandtabs(4) if ord(char) >= 32)
        lines.extend(textwrap.wrap(line, width=88, replace_whitespace=False, break_on_hyphens=False) or [""])
    pages = [lines[index : index + 50] for index in range(0, len(lines), 50)]
    writer = PdfWriter()
    writer.pdf_header = b"%PDF-1.4"
    font = DictionaryObject(
        {
            NameObject("/Type"): NameObject("/Font"),
            NameObject("/Subtype"): NameObject("/Type1"),
            NameObject("/BaseFont"): NameObject("/Courier"),
            NameObject("/Encoding"): NameObject("/WinAnsiEncoding"),
        }
    )
    for index, page_lines in enumerate(pages, start=1):
        page = writer.add_blank_page(width=612, height=792)
        page[NameObject("/Resources")] = DictionaryObject(
            {
                NameObject("/Font"): DictionaryObject({NameObject("/F1"): font}),
            }
        )
        commands = ["BT /F1 9.5 Tf 13.5 TL 48 744 Td"]
        for line in page_lines:
            commands.extend([f"<{_literal(line)}> Tj", "T*"])
        commands.extend(["ET", f"BT /F1 9 Tf 48 32 Td <{_literal(f'Page {index} of {len(pages)}')}> Tj ET"])
        stream = DecodedStreamObject()
        stream.set_data("\n".join(commands).encode("ascii"))
        page.replace_contents(stream)
    output = BytesIO()
    writer.write(output)
    return output.getvalue()
