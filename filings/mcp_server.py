"""The MCP server filings-search (SPEC 8, 23.1).

Started as `uv run --directory <repository> python -m filings.mcp_server`. stdout carries
only the protocol; log lines go to stderr.
"""

import argparse
import functools
import logging
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Literal

import psycopg
from mcp.server import MCPServer
from mcp.server.mcpserver.exceptions import ToolError
from mcp.types import ToolAnnotations

from filings import db
from filings.chunk import header
from filings.embed import Embedder
from filings.search import Scope, hybrid_search

logger = logging.getLogger(__name__)

mcp = MCPServer(name="filings-search")

PDF_URL = (
    "https://github.com/patronus-ai/financebench/blob/cc39aeb4afdf33909ee1412188bf89035950c2eb"
    "/pdfs/{doc_id}.pdf#page={page}"
)
MAX_K = 20
NOT_REACHABLE = (
    "the database at 127.0.0.1:5435 is not reachable: start it with `scripts/db.sh start`"
)
QUERY_TOO_LONG = (
    "the query is too long for the embedding model, which takes at most 510 tokens of the "
    "query with its instruction: shorten the query"
)
EDGAR_LABEL = " (page of the HTML as split here)"


@dataclass(frozen=True)
class Deps:
    connect: Callable[[], psycopg.Connection]
    embedder: Callable[[], Embedder]


_deps: Deps | None = None


def configure(deps: Deps) -> None:
    """Sets the Deps through which every tool call reaches the database and the embedder."""
    global _deps
    _deps = deps


def default_deps(model_dir: Path = Path("models/bge-base-en-v1.5")) -> Deps:
    """A read-only session at each `connect()`; one Embedder, loaded at the first call."""

    def connect() -> psycopg.Connection:
        return db.connect(read_only=True)

    @functools.cache
    def embedder() -> Embedder:
        return Embedder(model_dir)

    return Deps(connect=connect, embedder=embedder)


def _configured() -> Deps:
    if _deps is None:
        raise RuntimeError("filings.mcp_server: configure(deps) must be called before a tool")
    return _deps


def _connect(deps: Deps) -> psycopg.Connection:
    """Check 2 of SPEC 8: a database that cannot be reached gives a ToolError."""
    try:
        return deps.connect()
    except psycopg.Error as exc:
        raise ToolError(NOT_REACHABLE) from exc


class _QueryLength:
    """The embedder as `hybrid_search` calls it, with check 4 of SPEC 8: a query that has more
    than 510 tokens with its instruction, for which `embed_query` raises ValueError, raises
    ToolError from that error."""

    def __init__(self, embedder: Embedder) -> None:
        self._embedder = embedder

    def embed_query(self, text: str):
        try:
            return self._embedder.embed_query(text)
        except ValueError as exc:
            raise ToolError(QUERY_TOO_LONG) from exc


def _check_scope(conn, corpus: str, doc_id: str | None, company: str | None) -> None:
    """Check 3 of SPEC 8: a doc_id or company that no document of the corpus has."""
    if doc_id is not None:
        found = conn.execute(
            "SELECT 1 FROM documents WHERE corpus = %s AND doc_id = %s", (corpus, doc_id)
        ).fetchone()
        if found is None:
            raise ToolError(
                f"doc_id {doc_id!r} is not a document of corpus {corpus}:"
                " list_documents gives the documents"
            )
    if company is not None:
        found = conn.execute(
            "SELECT 1 FROM documents WHERE corpus = %s AND company = %s LIMIT 1",
            (corpus, company),
        ).fetchone()
        if found is None:
            raise ToolError(
                f"company {company!r} has no document in corpus {corpus}:"
                " list_documents gives the companies, which must match exactly"
            )


def _citation(
    corpus: str, doc_id: str, page: int, company: str, form: str, source_url: str
) -> dict:
    """The label is the passage header; an EDGAR page says that it is a page of the split."""
    label = header(company, form, doc_id, page)
    if corpus == "edgar":
        label += EDGAR_LABEL
    return {"label": label, "url": citation_url(corpus, doc_id, page, source_url)}


@mcp.tool(annotations=ToolAnnotations(read_only_hint=True, open_world_hint=False))
def search_filings(
    query: str,
    doc_id: str | None = None,
    company: str | None = None,
    corpus: Literal["financebench", "edgar", "dev"] = "financebench",
    k: int = 10,
) -> dict:
    """Search SEC filings for the passages that answer a question.

    Hybrid search: a vector search and a full-text search over the corpus, fused by
    reciprocal rank. Returns at most k passages (1 to 20), best first, each with its chunk
    key, fused score, document, form, page, text and a citation (label and URL). doc_id
    narrows the search to one document and company to one company, by exact name, as
    list_documents gives them. corpus is financebench (the evaluated filings), edgar
    (recent filings of three companies, pages split from the HTML) or dev.
    """
    deps = _configured()
    if not query.strip():
        raise ToolError("query is empty: give the words or the question to search for")
    if not 1 <= k <= MAX_K:
        raise ToolError(f"k is {k}: give a number of results from 1 to {MAX_K}")
    with _connect(deps) as conn:
        _check_scope(conn, corpus, doc_id, company)
        embedder = _QueryLength(deps.embedder())
        result = hybrid_search(conn, embedder, query, Scope(corpus, doc_id, company), k)
        doc_ids = sorted({passage.doc_id for passage in result.passages})
        sources = dict(
            conn.execute(
                "SELECT doc_id, source_url FROM documents WHERE doc_id = ANY(%s)", (doc_ids,)
            ).fetchall()
        )
    results = []
    for rank, ((key, score), passage) in enumerate(
        zip(result.fused, result.passages, strict=True), start=1
    ):
        results.append(
            {
                "rank": rank,
                "chunk": key,
                "score": score,
                "doc_id": passage.doc_id,
                "company": passage.company,
                "form": passage.form,
                "page": passage.page,
                "text": passage.text,
                "citation": _citation(
                    corpus,
                    passage.doc_id,
                    passage.page,
                    passage.company,
                    passage.form,
                    sources[passage.doc_id],
                ),
            }
        )
    return {
        "query": query,
        "scope": {"corpus": corpus, "doc_id": doc_id, "company": company},
        "results": results,
    }


@mcp.tool(annotations=ToolAnnotations(read_only_hint=True, open_world_hint=False))
def get_page(doc_id: str, page: int) -> dict:
    """The full text of one page of a stored document, with its page count and citation.

    Pages are counted from 1, as the PDF counts them; an EDGAR document's pages are those
    of its HTML as split at page breaks.
    """
    deps = _configured()
    if page < 1:
        raise ToolError(f"page {page} does not exist: pages are counted from 1")
    with _connect(deps) as conn:
        found = conn.execute(
            "SELECT corpus, company, form, source_url, pages FROM documents WHERE doc_id = %s",
            (doc_id,),
        ).fetchone()
        if found is None:
            raise ToolError(
                f"doc_id {doc_id!r} is not a stored document: list_documents gives the documents"
            )
        corpus, company, form, source_url, pages = found
        if page > pages:
            raise ToolError(f"page {page} is past the end of {doc_id}, which has {pages} pages")
        row = conn.execute(
            "SELECT text FROM pages WHERE doc_id = %s AND page = %s", (doc_id, page)
        ).fetchone()
    if row is None:
        raise RuntimeError(f"{doc_id}: page {page} has no stored text; store the document again")
    return {
        "doc_id": doc_id,
        "company": company,
        "form": form,
        "page": page,
        "pages": pages,
        "text": row[0],
        "citation": _citation(corpus, doc_id, page, company, form, source_url),
    }


@mcp.tool(annotations=ToolAnnotations(read_only_hint=True, open_world_hint=False))
def list_documents(
    corpus: Literal["financebench", "edgar", "dev"] = "financebench",
    company: str | None = None,
) -> dict:
    """The stored documents of a corpus, sorted by doc_id.

    Each has its doc_id, company, form, page count and source URL. company narrows the
    list to one company, by exact name.
    """
    deps = _configured()
    query = "SELECT doc_id, company, form, pages, source_url FROM documents WHERE corpus = %s"
    params = [corpus]
    if company is not None:
        query += " AND company = %s"
        params.append(company)
    with _connect(deps) as conn:
        rows = conn.execute(query + ' ORDER BY doc_id COLLATE "C"', params).fetchall()
        if company is not None and not rows:
            raise ToolError(
                f"company {company!r} has no document in corpus {corpus}:"
                " list_documents without a company gives the companies"
            )
    names = ("doc_id", "company", "form", "pages", "source_url")
    return {"documents": [dict(zip(names, row, strict=True)) for row in rows]}


def citation_url(corpus: str, doc_id: str, page: int, source_url: str) -> str:
    """The link of a cited page (SPEC 8).

    A FinanceBench or development page: the PDF at the pinned commit on GitHub, with
    `#page=<page>`, never built on doc_link. An EDGAR page: the document's URL as it is.
    """
    if corpus in ("financebench", "dev"):
        return PDF_URL.format(doc_id=doc_id, page=page)
    if corpus == "edgar":
        return source_url
    raise ValueError(f"corpus: {corpus!r} is not financebench, dev or edgar")


def main(argv: list[str] | None = None) -> int:
    """Loads the model, logs `filings-search ready`, and serves on stdio until stdin closes."""
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    argparse.ArgumentParser(
        prog="python -m filings.mcp_server",
        description="The MCP server filings-search, on stdio (SPEC 8). It takes no argument.",
    ).parse_args(argv)
    deps = default_deps()
    configure(deps)
    deps.embedder()  # the model is loaded at start, before the first request
    logger.info("filings-search ready")
    mcp.run(transport="stdio")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
