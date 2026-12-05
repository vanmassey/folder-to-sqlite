"""SQLite indexing and full-text search."""

import os
import sqlite3
from pathlib import Path


class IndexingError(Exception):
    """An expected indexing or search failure."""


class FtsUnavailableError(IndexingError):
    """The SQLite library does not provide FTS5."""


def _create_fts_table(connection: sqlite3.Connection) -> None:
    connection.execute(
        "CREATE VIRTUAL TABLE IF NOT EXISTS files_fts USING fts5(path, content)"
    )


def _ensure_schema(connection: sqlite3.Connection) -> None:
    try:
        with connection:
            connection.execute(
                """
                CREATE TABLE IF NOT EXISTS files (
                    path TEXT PRIMARY KEY,
                    extension TEXT NOT NULL,
                    size INTEGER NOT NULL,
                    mtime REAL NOT NULL,
                    content TEXT NOT NULL
                )
                """
            )
            _create_fts_table(connection)
    except sqlite3.OperationalError as error:
        if "fts5" in str(error).lower() or "no such module" in str(error).lower():
            raise FtsUnavailableError(
                "This SQLite installation does not support FTS5. "
                "Use a Python build with SQLite FTS5 enabled."
            ) from error
        raise


def _delete_file(connection: sqlite3.Connection, relative_path: str) -> None:
    connection.execute("DELETE FROM files_fts WHERE path = ?", (relative_path,))
    connection.execute("DELETE FROM files WHERE path = ?", (relative_path,))


def _is_unchanged(
    existing: dict[str, tuple[int, float]], relative_path: str, size: int, mtime: float
) -> bool:
    return existing.get(relative_path) == (size, mtime)


def index_directory(
    source: Path, database: Path, *, update: bool = False
) -> tuple[int, int]:
    """Index UTF-8 text files, returning (indexed, skipped) counts."""
    source = source.resolve()
    database = database.resolve()
    if not source.is_dir():
        raise IndexingError(f"Source is not a directory: {source}")

    try:
        connection = sqlite3.connect(database)
    except sqlite3.Error as error:
        raise IndexingError(f"Cannot open database {database}: {error}") from error

    indexed = 0
    skipped = 0
    try:
        _ensure_schema(connection)
        with connection:
            if update:
                existing = {
                    path: (size, mtime)
                    for path, size, mtime in connection.execute(
                        "SELECT path, size, mtime FROM files"
                    )
                }
            else:
                existing = {}
                connection.execute("DELETE FROM files_fts")
                connection.execute("DELETE FROM files")

            present_paths: set[str] = set()
            excluded_paths = {
                database,
                Path(f"{database}-journal"),
                Path(f"{database}-wal"),
                Path(f"{database}-shm"),
            }

            for root, directories, filenames in os.walk(source, followlinks=False):
                root_path = Path(root)
                directories[:] = [
                    name
                    for name in directories
                    if not (root_path / name).is_symlink()
                ]

                for filename in filenames:
                    path = root_path / filename
                    if path.is_symlink():
                        skipped += 1
                        continue

                    resolved_path = path.resolve()
                    if resolved_path in excluded_paths:
                        continue

                    relative_path = path.relative_to(source).as_posix()
                    present_paths.add(relative_path)
                    try:
                        stat = path.stat()
                    except OSError:
                        skipped += 1
                        _delete_file(connection, relative_path)
                        continue

                    size = stat.st_size
                    mtime = stat.st_mtime
                    if update and _is_unchanged(
                        existing, relative_path, size, mtime
                    ):
                        continue

                    try:
                        content = path.read_text(encoding="utf-8")
                        if "\0" in content:
                            raise UnicodeError("binary file")
                    except (OSError, UnicodeError):
                        skipped += 1
                        _delete_file(connection, relative_path)
                        continue

                    extension = path.suffix.lower()
                    connection.execute(
                        """
                        INSERT OR REPLACE INTO files
                            (path, extension, size, mtime, content)
                        VALUES (?, ?, ?, ?, ?)
                        """,
                        (relative_path, extension, size, mtime, content),
                    )
                    connection.execute(
                        "DELETE FROM files_fts WHERE path = ?", (relative_path,)
                    )
                    connection.execute(
                        "INSERT INTO files_fts (path, content) VALUES (?, ?)",
                        (relative_path, content),
                    )
                    indexed += 1

            if update:
                for stale_path in existing.keys() - present_paths:
                    _delete_file(connection, stale_path)

        return indexed, skipped
    except sqlite3.Error as error:
        raise IndexingError(f"Could not index files into {database}: {error}") from error
    finally:
        connection.close()


def search_database(database: Path, query: str) -> list[tuple[str, str]]:
    """Search indexed contents and return matching paths with snippets."""
    try:
        connection = sqlite3.connect(database)
    except sqlite3.Error as error:
        raise IndexingError(f"Cannot open database {database}: {error}") from error

    try:
        tables = {
            row[0]
            for row in connection.execute(
                "SELECT name FROM sqlite_master WHERE type = 'table'"
            )
        }
        if "files_fts" not in tables:
            raise IndexingError(
                "This database does not have a full-text index. "
                "Index a source directory first."
            )
        try:
            literal_query = '"' + query.replace('"', '""') + '"'
            return list(
                connection.execute(
                    """
                    SELECT path, snippet(files_fts, 1, '[', ']', '...', 10)
                    FROM files_fts
                    WHERE files_fts MATCH ?
                    """,
                    (literal_query,),
                )
            )
        except sqlite3.OperationalError as error:
            raise IndexingError(f"Could not search for {query!r}: {error}") from error
    except sqlite3.Error as error:
        raise IndexingError(f"Could not read database {database}: {error}") from error
    finally:
        connection.close()
