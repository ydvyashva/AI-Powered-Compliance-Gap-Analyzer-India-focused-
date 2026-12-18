from pathlib import Path
from pypdf import PdfReader
from docx import Document as DocxDocument

def extract_text(path: str, content_type: str = ""):
    suffix = Path(path).suffix.lower()
    pages = []
    if suffix == ".pdf":
        reader = PdfReader(path)
        pages = [page.extract_text() or "" for page in reader.pages]
        return "\n\n".join(pages), [{"page": i + 1, "text": text} for i, text in enumerate(pages)]
    if suffix in (".docx", ".doc"):
        text = "\n".join(p.text for p in DocxDocument(path).paragraphs)
        return text, [{"page": 1, "text": text}]
    text = Path(path).read_text(encoding="utf-8", errors="replace")
    return text, [{"page": 1, "text": text}]

def chunk_text(pages, chunk_size=900, overlap=150):
    chunks = []
    for page in pages:
        text = page["text"].strip()
        start = 0
        while start < len(text):
            chunk = text[start:start + chunk_size]
            if chunk:
                chunks.append({"text": chunk, "page": page["page"]})
            start += chunk_size - overlap
    return chunks
