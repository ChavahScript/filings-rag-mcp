"""The MCP server filings-search (SPEC 8, 23.1).

The tools are registered as SPEC 8 states; their bodies are written at M2.
"""

from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Literal

import psycopg
from mcp.server import MCPServer
from mcp.types import ToolAnnotations

from filings.embed import Embedder

mcp = MCPServer(name="filings-search")


@dataclass(frozen=True)
class Deps:
    connect: Callable[[], psycopg.Connection]
    embedder: Callable[[], Embedder]


def configure(deps: Deps) -> None:
    raise NotImplementedError


def default_deps(model_dir: Path = Path("models/bge-base-en-v1.5")) -> Deps:
    raise NotImplementedError


@mcp.tool(annotations=ToolAnnotations(read_only_hint=True, open_world_hint=False))
def search_filings(
    query: str,
    doc_id: str | None = None,
    company: str | None = None,
    corpus: Literal["financebench", "edgar", "dev"] = "financebench",
    k: int = 10,
) -> dict:
    raise NotImplementedError


@mcp.tool(annotations=ToolAnnotations(read_only_hint=True, open_world_hint=False))
def get_page(doc_id: str, page: int) -> dict:
    raise NotImplementedError


@mcp.tool(annotations=ToolAnnotations(read_only_hint=True, open_world_hint=False))
def list_documents(
    corpus: Literal["financebench", "edgar", "dev"] = "financebench",
    company: str | None = None,
) -> dict:
    raise NotImplementedError


def citation_url(corpus: str, doc_id: str, page: int, source_url: str) -> str:
    raise NotImplementedError


def main(argv: list[str] | None = None) -> int:
    raise NotImplementedError


if __name__ == "__main__":
    raise SystemExit(main())
