"""MongoDB connection for Smart_Document_Search.

Settings are read from environment variables, which can be put in a `.env` file
in the project root (see `.env.example`). Variables already set in the shell
take precedence over values in `.env`.

    MONGODB_USERNAME / MONGODB_PASSWORD   credentials (optional for a local server)
    MONGODB_HOST                          e.g. localhost:27017 or cluster0.xxxxx.mongodb.net
    MONGODB_SCHEME                        mongodb (default) or mongodb+srv for Atlas
    MONGODB_DB                            database name (default: smart_document_search)
    MONGODB_URI                           full connection string; overrides the parts above

Run this file directly to test the connection:

    python db.py
"""

import os
import sys
from pathlib import Path
from urllib.parse import quote_plus

from pymongo import MongoClient
from pymongo.errors import ConfigurationError, OperationFailure, PyMongoError

DEFAULT_HOST = "localhost:27017"
DEFAULT_SCHEME = "mongodb"
DEFAULT_DB = "smart_document_search"
ENV_FILE = Path(__file__).resolve().parent / ".env"

_client = None


def load_env(path: Path = ENV_FILE) -> None:
    """Load KEY=VALUE lines from a .env file into os.environ.

    Blank lines and lines starting with # are ignored, surrounding quotes are
    stripped, and variables already set in the environment are not overwritten.
    """
    if not path.is_file():
        return
    for line in path.read_text().splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        key, value = key.strip(), value.strip()
        if len(value) >= 2 and value[0] == value[-1] and value[0] in "\"'":
            value = value[1:-1]
        os.environ.setdefault(key, value)


load_env()


def build_uri() -> str:
    """Return the connection string, from MONGODB_URI or the individual parts."""
    uri = os.environ.get("MONGODB_URI")
    if uri:
        return uri
    scheme = os.environ.get("MONGODB_SCHEME") or DEFAULT_SCHEME
    host = os.environ.get("MONGODB_HOST") or DEFAULT_HOST
    user = os.environ.get("MONGODB_USERNAME")
    password = os.environ.get("MONGODB_PASSWORD")
    if user:
        # Usernames and passwords must be URL-encoded (e.g. @ : / in a password).
        auth = quote_plus(user) + (f":{quote_plus(password)}" if password else "") + "@"
    else:
        auth = ""
    return f"{scheme}://{auth}{host}/"


def redacted_uri() -> str:
    """The connection string with the password hidden, safe to print."""
    uri = build_uri()
    password = os.environ.get("MONGODB_PASSWORD")
    return uri.replace(quote_plus(password), "****") if password else uri


def get_client() -> MongoClient:
    """Return a shared MongoClient, creating it on first use."""
    global _client
    if _client is None:
        _client = MongoClient(build_uri(), serverSelectionTimeoutMS=5000, appname="smart-document-search")
    return _client


def get_db():
    """Return the project's database handle."""
    return get_client()[os.environ.get("MONGODB_DB") or DEFAULT_DB]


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
    print(f"Connecting to {redacted_uri()} ...")
    try:
        info = check_connection()
    except ConfigurationError as e:
        sys.exit(f"Invalid connection settings: {e}")
    except OperationFailure as e:
        sys.exit(f"Connected, but authentication/authorization failed: {e}")
    except PyMongoError as e:
        sys.exit(f"Could not reach MongoDB: {e}")
    finally:
        close()
    print(f"Connected. MongoDB {info['server_version']}, database '{info['database']}'.")
