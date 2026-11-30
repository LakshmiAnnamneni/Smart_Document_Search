"""MCP server that lets an AI agent search the Smart_Document_Search MongoDB.

Connection settings come from .env via db.py (see .env.example). All tools are
read-only. Run over stdio for local agents:

    venv/bin/python server.py

Register with Claude Code:

    claude mcp add smart-docs -- /path/to/Smart_Document_Search/venv/bin/python /path/to/Smart_Document_Search/server.py

Expected document shape (fields are optional):
    { "title": str, "content": str, "source": str, "tags": [str], ... }
"""

import json
import logging
import os
import re
import sys

from bson import ObjectId
from bson.errors import InvalidId
from mcp.server.mcpserver import MCPServer
from pymongo.errors import PyMongoError

import db

# stdio MCP servers must keep stdout for protocol messages, so log to stderr.
logging.basicConfig(stream=sys.stderr, level=logging.INFO, format="%(levelname)s %(message)s")
log = logging.getLogger("smart-docs")

COLLECTION = os.environ.get("MONGODB_COLLECTION", "Documents")
SEARCH_FIELDS = ("title", "content", "source", "tags")
SNIPPET_CHARS = 300
MAX_LIMIT = 50
DB_ERROR = "Database error occurred. Check the server logs for details."

mcp = MCPServer("SmartDocumentSearch")


def _collection():
    return db.get_db()[COLLECTION]


def _has_text_index(coll) -> bool:
    return any("text" in dict(ix["key"]).values() for ix in coll.list_indexes())


def _summarize(doc: dict) -> dict:
    """Make a document JSON-safe and trim long content to a snippet."""
    out = {"id": str(doc.pop("_id"))}
    for key, value in doc.items():
        if key == "content" and isinstance(value, str) and len(value) > SNIPPET_CHARS:
            value = value[:SNIPPET_CHARS].rstrip() + "…"
        out[key] = value
    return out


def _to_json(data) -> str:
    return json.dumps(data, indent=2, default=str, ensure_ascii=False)


@mcp.tool()
def search_documents(query: str, limit: int = 10) -> str:
    """Search documents by keywords in their title, content, source, or tags.

    Returns up to `limit` matches (max 50), each with its id and a content snippet.
    """
    query = query.strip()
    if not query:
        return "Please provide a search query."
    limit = max(1, min(int(limit), MAX_LIMIT))
    try:
        coll = _collection()
        if _has_text_index(coll):
            # Ranked full-text search using the collection's text index.
            cursor = (
                coll.find({"$text": {"$search": query}}, {"score": {"$meta": "textScore"}})
                .sort([("score", {"$meta": "textScore"})])
                .limit(limit)
            )
        else:
            # Fallback: case-insensitive match on any word. re.escape keeps user
            # input from being interpreted as a regex (the Mongo analogue of a
            # parameterized SQL query).
            words = [re.escape(w) for w in query.split()]
            pattern = "|".join(words)
            cursor = coll.find(
                {"$or": [{f: {"$regex": pattern, "$options": "i"}} for f in SEARCH_FIELDS]}
            ).limit(limit)
        results = [_summarize(d) for d in cursor]
    except PyMongoError:
        log.exception("search_documents failed")
        return DB_ERROR
    if not results:
        return f"No documents found matching {query!r}."
    return _to_json(results)


@mcp.tool()
def get_document(document_id: str) -> str:
    """Fetch one document in full by its id (as returned by search_documents)."""
    try:
        oid = ObjectId(document_id)
    except (InvalidId, TypeError):
        return f"Invalid document id: {document_id!r}."
    try:
        doc = _collection().find_one({"_id": oid})
    except PyMongoError:
        log.exception("get_document failed")
        return DB_ERROR
    if doc is None:
        return f"No document with id {document_id}."
    doc["id"] = str(doc.pop("_id"))
    return _to_json(doc)


@mcp.tool()
def collection_stats() -> str:
    """Report how many documents are stored and whether full-text search is enabled."""
    try:
        coll = _collection()
        stats = {
            "database": coll.database.name,
            "collection": COLLECTION,
            "document_count": coll.count_documents({}),
            "full_text_index": _has_text_index(coll),
        }
    except PyMongoError:
        log.exception("collection_stats failed")
        return DB_ERROR
    return _to_json(stats)


if __name__ == "__main__":
    # Runs the server over standard input/output (stdio) for local agents.
    mcp.run()
