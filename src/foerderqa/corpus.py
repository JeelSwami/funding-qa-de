"""Turn the source PDFs into text chunks that keep their document and page."""
import json
import re
from pathlib import Path

from pypdf import PdfReader

ROOT = Path(__file__).resolve().parents[2]
RAW = ROOT / "data" / "raw"
CHUNKS = ROOT / "data" / "chunks.json"

CHUNK_CHARS = 1000
OVERLAP_LINES = 2

# Every DFG page starts with the same four-line letterhead.
DFG_HEADER = re.compile(
    r"^DFG-Vordruck [^\n]*\n\s*Deutsche Forschungsgemeinschaft[^\n]*\n[^\n]*Kennedyallee[^\n]*\n[^\n]*www\.dfg\.de[^\n]*\n?"
)
ERC_PAGE_NUMBER = re.compile(r"^\s*\d{1,3}\s*\n")


def clean_page(text: str, org: str) -> str:
    text = text.replace("­", "")
    text = DFG_HEADER.sub("", text) if org == "DFG" else ERC_PAGE_NUMBER.sub("", text)
    # German PDFs hyphenate at line ends. Join "Kar-\nrierephasen" to
    # "Karrierephasen", but keep the hyphen in "Emmy Noether-\nGruppe".
    text = re.sub(r"(\w)-\s*\n\s*([a-zäöüß])", r"\1\2", text)
    text = re.sub(r"(\w)-\s*\n\s*([A-ZÄÖÜ])", r"\1-\2", text)
    return text


def normalise(text: str) -> str:
    return " ".join(text.split())


def page_lines(source: dict) -> list[tuple[int, str]]:
    reader = PdfReader(RAW / f"{source['id']}.pdf")
    lines = []
    for number, page in enumerate(reader.pages, start=1):
        cleaned = clean_page(page.extract_text() or "", source["org"])
        lines += [(number, line.strip()) for line in cleaned.split("\n") if line.strip()]
    return lines


def chunk_lines(lines: list[tuple[int, str]]) -> list[dict]:
    chunks, current = [], []
    for item in lines:
        current.append(item)
        if sum(len(line) + 1 for _, line in current) >= CHUNK_CHARS:
            chunks.append(current)
            current = current[-OVERLAP_LINES:]
    if len(current) > OVERLAP_LINES or not chunks:
        chunks.append(current)
    return [
        {"page": c[0][0], "page_end": c[-1][0], "text": normalise(" ".join(line for _, line in c))}
        for c in chunks
    ]


def build() -> list[dict]:
    sources = json.loads((ROOT / "sources.json").read_text())
    chunks = []
    for source in sources:
        for n, chunk in enumerate(chunk_lines(page_lines(source))):
            chunks.append({
                "id": f"{source['id']}#{n}",
                "doc": source["id"],
                "org": source["org"],
                "lang": source["lang"],
                "title": source["title"],
                **chunk,
            })
    CHUNKS.write_text(json.dumps(chunks, ensure_ascii=False, indent=1))
    return chunks


def load() -> list[dict]:
    return json.loads(CHUNKS.read_text())
