"""TESTING section 8: the MCP server (SPEC 8, 23.1)."""

from __future__ import annotations

import asyncio
import inspect
import logging
import re
import sys
import typing
from typing import Literal

import anyio
import pgutil
import psycopg
import pytest
from mcp import Client, StdioServerParameters
from mcp.client.stdio import stdio_client
from mcp.server.mcpserver.exceptions import ToolError
from testsupport import shared_embedder

from filings import mcp_server
from filings.search import Scope, hybrid_search

TOOLS = ["get_page", "list_documents", "search_filings"]
CORPUS = Literal["financebench", "edgar", "dev"]
EMPTY = inspect.Parameter.empty
PINNED = (
    "https://github.com/patronus-ai/financebench/blob/cc39aeb4afdf33909ee1412188bf89035950c2eb/pdfs"
)


class Recorder:
    """A fake Deps.connect or Deps.embedder that records its calls and must not be called."""

    def __init__(self) -> None:
        self.calls: list[tuple] = []

    def __call__(self, *args, **kwargs):
        self.calls.append((args, kwargs))
        raise AssertionError("a fake of Deps was called")


def _as_dict(value) -> dict:
    """A tool's return value: the `dict` of SPEC 8, also when called directly (SPEC 23.1)."""
    assert isinstance(value, dict), type(value)
    return value


# --- T8.1 -------------------------------------------------------------------------------


def test_t8_1_tool_list():
    """T8.1 (SPEC 8): exactly three tools, parameters and defaults as SPEC 8, read-only."""
    tools = asyncio.run(mcp_server.mcp.list_tools())
    assert sorted(tool.name for tool in tools) == TOOLS
    by_name = {tool.name: tool for tool in tools}

    expected = {
        "search_filings": (
            [("query", EMPTY), ("doc_id", None), ("company", None)]
            + [("corpus", "financebench"), ("k", 10)],
            {"query": str, "doc_id": str | None, "company": str | None, "corpus": CORPUS, "k": int},
        ),
        "get_page": ([("doc_id", EMPTY), ("page", EMPTY)], {"doc_id": str, "page": int}),
        "list_documents": (
            [("corpus", "financebench"), ("company", None)],
            {"corpus": CORPUS, "company": str | None},
        ),
    }
    for name, (parameters, hints) in expected.items():
        function = getattr(mcp_server, name)
        signature = inspect.signature(function)
        assert [(p.name, p.default) for p in signature.parameters.values()] == parameters, name
        got = typing.get_type_hints(function)
        got.pop("return", None)
        assert got == hints, name

        tool = by_name[name]
        schema = tool.input_schema
        assert list(schema["properties"]) == [p for p, _ in parameters], name
        required = sorted(p for p, default in parameters if default is EMPTY)
        assert sorted(schema.get("required", [])) == required, name
        for parameter, default in parameters:
            if default is not EMPTY:
                assert schema["properties"][parameter]["default"] == default, (name, parameter)
        assert tool.annotations is not None, name
        assert tool.annotations.read_only_hint is True, name
        assert tool.annotations.open_world_hint is False, name

    search = by_name["search_filings"].input_schema["properties"]
    assert search["corpus"]["enum"] == ["financebench", "edgar", "dev"]
    assert search["query"]["type"] == "string"
    assert search["k"]["type"] == "integer"
    assert by_name["get_page"].input_schema["properties"]["page"]["type"] == "integer"
    listing = by_name["list_documents"].input_schema["properties"]
    assert listing["corpus"]["enum"] == ["financebench", "edgar", "dev"]


# --- T8.2 -------------------------------------------------------------------------------


@pytest.mark.db
@pytest.mark.model
def test_t8_2_search_result_fields(model_dir):
    """T8.2 (SPEC 7, 8): a search_filings result on toy rows.

    A dict with the fields of SPEC 8; rank counts from 1; each result's text is its chunk's
    text, without the header; its score equals, as a float and unrounded, the chunk's score
    in `fused` of hybrid_search with the same query and scope on the same database; the
    citation label is the header, and the URL is citation_url of the chunk's document and
    page.
    """
    embedder = shared_embedder(model_dir)
    doc_id, corpus, company, form = "TOY_2020_10K", "financebench", "Toyco", "Form 10-K"
    source_url = "https://example.com/toy-annual-report.pdf"
    pages = [
        "Total revenue was 120 million dollars, up from 100 million dollars.",
        "The company had 450 employees at the end of the year.",
    ]
    query = "What was total revenue?"
    with pgutil.toy_database() as dsn:
        with psycopg.connect(dsn) as conn:
            pgutil.add_document(
                conn,
                doc_id,
                corpus=corpus,
                company=company,
                form=form,
                source_url=source_url,
                pages=pages,
            )
            for page, text in enumerate(pages, start=1):
                embed_text = f"{company}, {form}, {doc_id}, page {page}" + "\n" + text
                vector = embedder.embed_passages([embed_text])[0]
                pgutil.add_chunk(
                    conn,
                    doc_id,
                    page,
                    0,
                    corpus=corpus,
                    company=company,
                    embed_text=embed_text,
                    embedding=[float(x) for x in vector],
                    end_char=len(text),
                )
        connect = pgutil.read_only_connector(dsn)
        mcp_server.configure(mcp_server.Deps(connect=connect, embedder=lambda: embedder))
        result = _as_dict(mcp_server.search_filings(query))
        with connect() as conn:
            direct = hybrid_search(conn, embedder, query, Scope(corpus))
    fused = dict(direct.fused)

    assert set(result) == {"query", "scope", "results"}
    assert result["query"] == query
    assert result["scope"] == {"corpus": corpus, "doc_id": None, "company": None}
    results = result["results"]
    assert len(results) == 2  # the vector list holds every chunk of the scope (SPEC 7)
    assert [item["rank"] for item in results] == [1, 2]
    assert [item["chunk"] for item in results] == [key for key, _ in direct.fused]  # SPEC 8
    for item in results:
        assert set(item) == {
            "rank",
            "chunk",
            "score",
            "doc_id",
            "company",
            "form",
            "page",
            "text",
            "citation",
        }
        page = item["page"]
        assert (item["doc_id"], item["company"], item["form"]) == (doc_id, company, form)
        assert item["chunk"] == f"{doc_id}:p{page}:c0"
        assert isinstance(item["score"], float)
        assert item["score"] == fused[item["chunk"]]
        assert item["text"] == pages[page - 1]  # the chunk text: here the whole page
        assert set(item["citation"]) == {"label", "url"}
        assert item["citation"]["label"] == f"{company}, {form}, {doc_id}, page {page}"
        assert item["citation"]["url"] == mcp_server.citation_url(corpus, doc_id, page, source_url)


# --- T8.3 -------------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("call", "names"),
    [
        (lambda: mcp_server.search_filings(""), "query"),
        (lambda: mcp_server.search_filings("   "), "query"),
        (lambda: mcp_server.search_filings("revenue", k=0), "k"),
        (lambda: mcp_server.search_filings("revenue", k=21), "k"),
        (lambda: mcp_server.get_page("TOY_2020_10K", 0), "page 0"),
    ],
    ids=["empty query", "query of spaces", "k=0", "k=21", "page 0"],
)
def test_t8_3_arguments_checked_before_any_connection(call, names):
    """T8.3 (SPEC 8): bad arguments raise ToolError naming the problem; no fake is called.
    The page is named as SPEC 23 (Messages) names one: `page 0`."""
    connect, embedder = Recorder(), Recorder()
    mcp_server.configure(mcp_server.Deps(connect=connect, embedder=embedder))
    with pytest.raises(ToolError) as info:
        call()
    message = str(info.value)
    if names == "k":
        assert re.search(r"\bk\b", message), message
    elif names == "page 0":
        assert re.search(r"(?<!\w)page 0(?!\w)", message), message
    else:
        assert names in message.lower(), message
    assert connect.calls == []
    assert embedder.calls == []


# --- T8.4 -------------------------------------------------------------------------------


@pytest.mark.db
@pytest.mark.model
@pytest.mark.data
def test_t8_4_tool_and_in_process_search_agree(model_dir, dev_pdfs):
    """T8.4 (SPEC 8): search_filings and hybrid_search give the same chunks in order.

    For each development document and each of the five queries of TESTING section 7.
    """
    dsn = pgutil.corpus_dsn()
    pgutil.require_dev_corpus(dsn)
    embedder = shared_embedder(model_dir)
    mcp_server.configure(
        mcp_server.Deps(connect=pgutil.read_only_connector(dsn), embedder=lambda: embedder)
    )
    with pgutil.read_only_connector(dsn)() as conn:
        for doc_id in pgutil.DEV_DOC_IDS:
            for query in pgutil.DEV_QUERIES:
                tool = _as_dict(mcp_server.search_filings(query, doc_id=doc_id, corpus="dev"))
                direct = hybrid_search(conn, embedder, query, Scope("dev", doc_id=doc_id))
                tool_keys = [item["chunk"] for item in tool["results"]]
                assert tool_keys == [p.key for p in direct.passages], (doc_id, query)


# --- T8.5 -------------------------------------------------------------------------------


@pytest.mark.model
def test_t8_5_stdio_subprocess(model_dir, repo_root, tmp_path, caplog):
    """T8.5 (SPEC 8, 23): the server as a stdio subprocess lists its three tools.

    A stdout line that is not protocol would reach the client's parser, which logs
    "Failed to parse JSONRPC message from server" (mcp/client/stdio.py, mcp 2.3.0). The
    line "filings-search ready", which main logs at INFO once the model has loaded, reaches
    the server's stderr through main's logging.basicConfig; this is the one test that reads
    stderr, that of the server's own process (TESTING, "Messages").
    """
    caplog.set_level(logging.ERROR, logger="mcp.client.stdio")
    err_path = tmp_path / "err.txt"

    async def main():
        with open(err_path, "w", encoding="utf-8") as err:
            async with Client(
                stdio_client(
                    StdioServerParameters(
                        command=sys.executable,
                        args=["-m", "filings.mcp_server"],
                        cwd=repo_root,
                    ),
                    errlog=err,
                )
            ) as client:
                return await client.list_tools()

    listed = anyio.run(main)
    assert sorted(tool.name for tool in listed.tools) == TOOLS
    stdio_records = [r for r in caplog.records if r.name.startswith("mcp.client.stdio")]
    assert not stdio_records, [r.getMessage() for r in stdio_records]
    lines = err_path.read_text(encoding="utf-8").splitlines()
    assert "filings-search ready" in lines


# --- T8.6 -------------------------------------------------------------------------------


@pytest.mark.db
def test_t8_6_server_connection_is_read_only(monkeypatch):
    """T8.6 (SPEC 8): a write through default_deps().connect() is rejected as read-only.

    FILINGS_DSN points the server's connection at a temporary database (SPEC 2), so that
    nothing could be written to the corpus even if the session were not read-only.
    """
    for name in ("PGHOSTADDR", "PGSERVICE"):
        monkeypatch.delenv(name, raising=False)
    with pgutil.toy_database() as dsn:
        monkeypatch.setenv("FILINGS_DSN", dsn)
        conn = mcp_server.default_deps().connect()
        try:
            with pytest.raises(psycopg.errors.ReadOnlySqlTransaction):
                pgutil.add_document(
                    conn,
                    "TOY_2020_10K",
                    corpus="financebench",
                    company="Toyco",
                    form="Form 10-K",
                    source_url="https://example.com/toy.pdf",
                    pages=["Page one."],
                )
        finally:
            conn.rollback()
            conn.close()


# --- T8.7 -------------------------------------------------------------------------------


@pytest.mark.parametrize(
    "call",
    [
        lambda: mcp_server.search_filings("revenue growth"),
        lambda: mcp_server.get_page("TOY_2020_10K", 1),
        lambda: mcp_server.list_documents(),
    ],
    ids=["search_filings", "get_page", "list_documents"],
)
def test_t8_7_database_down(call):
    """T8.7 (SPEC 8): a connect that raises psycopg.OperationalError gives a ToolError."""
    connects = []

    def connect():
        connects.append(1)
        raise psycopg.OperationalError("connection refused")

    embedder = Recorder()
    mcp_server.configure(mcp_server.Deps(connect=connect, embedder=embedder))
    with pytest.raises(ToolError) as info:
        call()
    assert "scripts/db.sh start" in str(info.value)
    assert embedder.calls == []


# --- T8.8 -------------------------------------------------------------------------------


@pytest.mark.parametrize(
    "doc_link",
    [
        "https://example.com/annual-report.pdf",
        "https://example.com/viewer?document=annual-report",
        f"{PINNED}/3M_2018_10K.pdf",
        "",
    ],
)
def test_t8_8_citation_url_financebench(doc_link):
    """T8.8 (SPEC 8): a FinanceBench page links to the pinned PDF, whatever the doc_link."""
    url = mcp_server.citation_url("financebench", "3M_2018_10K", 59, doc_link)
    assert url == f"{PINNED}/3M_2018_10K.pdf#page=59"


def test_t8_8_citation_url_dev_and_edgar():
    """T8.8 (SPEC 8): a development page adds #page=; an EDGAR page has no fragment."""
    source = f"{PINNED}/APPLE_2022_10K.pdf"
    assert mcp_server.citation_url("dev", "APPLE_2022_10K", 1, source) == source + "#page=1"
    edgar = "https://www.sec.gov/Archives/x.htm"
    assert mcp_server.citation_url("edgar", "D", 3, edgar) == edgar


@pytest.mark.db
def test_t8_8_citation_of_an_edgar_page():
    """T8.8 (SPEC 4, 8, 19), on toy rows: the citation of get_page for a page of an EDGAR
    document is the header of SPEC 4 followed by " (page of the HTML as split here)", and
    the document's URL with no fragment; the embedder is not called."""
    doc_id = "EDGAR_66740_000006674025000010"
    with pgutil.toy_database() as dsn:
        with psycopg.connect(dsn) as conn:
            pgutil.add_document(
                conn,
                doc_id,
                corpus="edgar",
                company="3M",
                form="Form 10-K",
                source_url="https://www.sec.gov/Archives/x.htm",
                pages=["Page one of the toy filing.", "Page two.", "Page three."],
            )
        embedder = Recorder()
        mcp_server.configure(
            mcp_server.Deps(connect=pgutil.read_only_connector(dsn), embedder=embedder)
        )
        result = _as_dict(mcp_server.get_page(doc_id, 3))
    assert result["citation"] == {
        "label": "3M, Form 10-K, EDGAR_66740_000006674025000010, page 3"
        " (page of the HTML as split here)",
        "url": "https://www.sec.gov/Archives/x.htm",
    }
    assert embedder.calls == []


# --- T8.9 -------------------------------------------------------------------------------


@pytest.mark.db
def test_t8_9_unknown_scope_and_page():
    """T8.9 (SPEC 8): unknown doc_id or company, and a page past the end, name the value;
    the page is named as SPEC 23 (Messages) names one, `page <n>`, and the page count as
    a number of its own."""
    doc_id, pages = "TOY_2020_10K", 7
    with pgutil.toy_database() as dsn:
        with psycopg.connect(dsn) as conn:
            pgutil.add_document(
                conn,
                doc_id,
                corpus="financebench",
                company="Toyco",
                form="Form 10-K",
                source_url="https://example.com/toy.pdf",
                pages=[f"Page {n}." for n in range(1, pages + 1)],
            )
            pgutil.add_chunk(
                conn,
                doc_id,
                1,
                0,
                corpus="financebench",
                company="Toyco",
                embed_text="Toyco, Form 10-K, TOY_2020_10K, page 1\nPage 1.",
                embedding=pgutil.unit_vector(0),
            )
        embedder = Recorder()
        mcp_server.configure(
            mcp_server.Deps(connect=pgutil.read_only_connector(dsn), embedder=embedder)
        )
        cases = [
            (
                lambda: mcp_server.search_filings("revenue", doc_id="NOSUCH_2020_10K"),
                ["NOSUCH_2020_10K"],
            ),
            (lambda: mcp_server.search_filings("revenue", company="Nosuch Corp"), ["Nosuch Corp"]),
            (lambda: mcp_server.list_documents(company="Nosuch Corp"), ["Nosuch Corp"]),
            (
                lambda: mcp_server.get_page(doc_id, pages + 1),
                [f"page {pages + 1}", str(pages)],
            ),
        ]
        for call, named in cases:
            with pytest.raises(ToolError) as info:
                call()
            message = str(info.value)
            for value in named:
                assert re.search(rf"(?<![\w.]){re.escape(value)}(?![\w])", message), (
                    value,
                    message,
                )
    assert embedder.calls == []


# --- T8.10 ------------------------------------------------------------------------------


class FakeConnection:
    """A fake connection, used as psycopg's is, in a `with` block; it records its queries
    and finds no row."""

    def __init__(self) -> None:
        self.queries: list[tuple] = []

    def __enter__(self) -> FakeConnection:
        return self

    def __exit__(self, *exc_info) -> None:
        return None

    def execute(self, *args, **kwargs) -> FakeConnection:
        self.queries.append((args, kwargs))
        return self

    def fetchone(self) -> None:
        return None

    def fetchall(self) -> list:
        return []


def _raised_in(error: BaseException, function: str) -> bool:
    """Whether the traceback of error passes through a function of that name."""
    frame = error.__traceback__
    while frame is not None:
        if frame.tb_frame.f_code.co_name == function:
            return True
        frame = frame.tb_next
    return False


@pytest.mark.model
def test_t8_10_a_query_too_long_for_the_model(model_dir):
    """T8.10 (SPEC 5, 8, check 4): the query of T5.6 that has one token too many, 511 with
    QUERY_INSTRUCTION, raises ToolError, not ValueError, from the ValueError of embed_query,
    with a message that names the limit, 510."""
    from tokenizers import Tokenizer

    from filings.embed import QUERY_INSTRUCTION

    count = Tokenizer.from_file(str(model_dir / "tokenizer.json"))
    count.no_truncation()
    count.no_padding()

    def n_tokens(text: str) -> int:
        return len(count.encode(text, add_special_tokens=False).ids)

    n = n_tokens(QUERY_INSTRUCTION)
    over = " ".join(["a"] * (511 - n))
    assert n_tokens(QUERY_INSTRUCTION + over) == 511
    embedder = shared_embedder(model_dir)
    with pytest.raises(ValueError) as direct:
        embedder.embed_query(over)

    mcp_server.configure(
        mcp_server.Deps(connect=lambda: FakeConnection(), embedder=lambda: embedder)
    )
    with pytest.raises(ToolError) as info:
        mcp_server.search_filings(over)
    error = info.value
    assert not isinstance(error, ValueError)
    assert "510" in str(error), str(error)
    cause = error.__cause__
    assert isinstance(cause, ValueError), repr(cause)
    assert type(cause) is type(direct.value)
    assert str(cause) == str(direct.value)
    assert _raised_in(cause, "embed_query")
