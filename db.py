"""MongoDB connection for Smart_Document_Search.

The connection string is read from the MONGODB_URI environment variable so that
credentials never live in source code. Examples:

    export MONGODB_URI="mongodb://localhost:27017"
    export MONGODB_URI="mongodb+srv://<user>:<password>@<cluster>.mongodb.net/"

Optionally set MONGODB_DB to choose the database (default: smart_document_search).

Run this file directly to test the connection:

    python db.py
"""

import os
import sys

from pymongo import MongoClient
from pymongo.errors import ConfigurationError, OperationFailure, PyMongoError

DEFAULT_URI = "mongodb://localhost:27017"
DEFAULT_DB = "smart_document_search"

_client = None


def get_client() -> MongoClient:
    """Return a shared MongoClient, creating it on first use."""
    global _client
    if _client is None:
        uri = os.environ.get("MONGODB_URI", DEFAULT_URI)
        _client = MongoClient(uri, serverSelectionTimeoutMS=5000, appname="smart-document-search")
    return _client


def get_db():
    """Return the project's database handle."""
    return get_client()[os.environ.get("MONGODB_DB", DEFAULT_DB)]


def check_connection() -> dict:
    """Ping the server and return basic info. Raises PyMongoError on failure."""
    client = get_client()
    client.admin.command("ping")
    return {
        "server_version": client.server_info()["version"],
        "database": get_db().name,
    }


def close() -> None:
    """Close the shared client, if open."""
    global _client
    if _client is not None:
        _client.close()
        _client = None


if __name__ == "__main__":
    target = "MONGODB_URI" if "MONGODB_URI" in os.environ else f"default {DEFAULT_URI}"
    print(f"Connecting using {target} ...")
    try:
        info = check_connection()
    except ConfigurationError as e:
        sys.exit(f"Invalid connection string: {e}")
    except OperationFailure as e:
        sys.exit(f"Connected, but authentication/authorization failed: {e}")
    except PyMongoError as e:
        sys.exit(f"Could not reach MongoDB: {e}")
    finally:
        close()
    print(f"Connected. MongoDB {info['server_version']}, database '{info['database']}'.")
