import hashlib
from dataclasses import dataclass, field
from pathlib import Path

import pymupdf


@dataclass(slots=True)
class LoadedPage:
    page_number: int
    raw_text: str
    tables: list[list[list[str]]] = field(default_factory=list)


@dataclass(slots=True)
class LoadedPDF:
    path: Path
    filename: str
    sha256: str
    pages: list[LoadedPage]

    @property
    def raw_text(self) -> str:
        return "\n\n".join(page.raw_text.strip() for page in self.pages if page.raw_text.strip())


def clean_cell(value: str | None) -> str:
    if not value:
        return ""
    return " ".join(value.split())


def load_pdf(path: Path) -> LoadedPDF:
    data = path.read_bytes()
    digest = hashlib.sha256(data).hexdigest()
    pages: list[LoadedPage] = []
    with pymupdf.open(path) as doc:
        for index, page in enumerate(doc, start=1):
            text = page.get_text("text")
            extracted_tables: list[list[list[str]]] = []
            finder = page.find_tables()
            for table in finder.tables:
                rows = [[clean_cell(cell) for cell in row] for row in table.extract()]
                if rows:
                    extracted_tables.append(rows)
            pages.append(LoadedPage(page_number=index, raw_text=text, tables=extracted_tables))
    return LoadedPDF(path=path, filename=path.name, sha256=digest, pages=pages)


def load_all_pdfs(documents_dir: Path) -> list[LoadedPDF]:
    if not documents_dir.is_dir():
        raise FileNotFoundError(f"Documents directory not found: {documents_dir}")
    paths = sorted(documents_dir.glob("*.pdf"))
    return [load_pdf(path) for path in paths]
