import sqlite3
from pathlib import Path

import pytest
from click.testing import CliRunner

from folder_to_sqlite import indexer
from folder_to_sqlite.cli import main
from folder_to_sqlite.indexer import (
    FtsUnavailableError,
    IndexingError,
    index_directory,
    search_database,
)


def test_indexes_metadata_and_searches_nested_text_files(tmp_path: Path) -> None:
    source = tmp_path / "notes"
    nested = source / "projects"
    nested.mkdir(parents=True)
    note = nested / "plan.md"
    note.write_text("A searchable project plan.", encoding="utf-8")
    database = tmp_path / "notes.db"

    assert index_directory(source, database) == (1, 0)

    with sqlite3.connect(database) as connection:
        row = connection.execute(
            "SELECT path, extension, size, mtime, content FROM files"
        ).fetchone()
    assert row == (
        "projects/plan.md",
        ".md",
        note.stat().st_size,
        note.stat().st_mtime,
        "A searchable project plan.",
    )
    assert search_database(database, "searchable") == [
        ("projects/plan.md", "A [searchable] project plan.")
    ]

    result = CliRunner().invoke(main, ["search", str(database), "project"])
    assert result.exit_code == 0
    assert "projects/plan.md:" in result.output


def test_update_refreshes_changed_files_and_removes_deleted_files(
    tmp_path: Path,
) -> None:
    source = tmp_path / "source"
    source.mkdir()
    changed = source / "changed.txt"
    deleted = source / "deleted.txt"
    changed.write_text("old phrase", encoding="utf-8")
    deleted.write_text("deleted phrase", encoding="utf-8")
    database = tmp_path / "index.db"
    assert index_directory(source, database) == (2, 0)

    changed.write_text("fresh phrase with new content", encoding="utf-8")
    deleted.unlink()
    (source / "added.txt").write_text("added phrase", encoding="utf-8")

    result = CliRunner().invoke(
        main, [str(source), "-o", str(database), "--update"]
    )
    assert result.exit_code == 0
    assert "Indexed 2 file(s); skipped 0 file(s)." in result.output
    assert search_database(database, "old") == []
    assert search_database(database, "deleted") == []
    assert {path for path, _ in search_database(database, "phrase")} == {
        "changed.txt",
        "added.txt",
    }


def test_skips_binary_files_and_excludes_database_inside_source(tmp_path: Path) -> None:
    source = tmp_path / "source"
    source.mkdir()
    (source / "binary.dat").write_bytes(b"\x00\x01\x02")
    (source / "invalid.txt").write_bytes(b"\xff\xfe")
    (source / "readme.txt").write_text("ordinary text", encoding="utf-8")
    database = source / "index.db"

    assert index_directory(source, database) == (1, 2)

    with sqlite3.connect(database) as connection:
        assert connection.execute("SELECT COUNT(*) FROM files").fetchone()[0] == 1
    assert search_database(database, "ordinary") == [
        ("readme.txt", "[ordinary] text")
    ]


def test_does_not_follow_symlinks_outside_source(tmp_path: Path) -> None:
    source = tmp_path / "source"
    source.mkdir()
    outside = tmp_path / "outside.txt"
    outside.write_text("external-only-term", encoding="utf-8")
    try:
        (source / "linked.txt").symlink_to(outside)
    except (OSError, NotImplementedError) as error:
        pytest.skip(f"symlink creation is unavailable: {error}")
    (source / "inside.txt").write_text("internal text", encoding="utf-8")
    database = tmp_path / "index.db"

    assert index_directory(source, database) == (1, 1)
    assert search_database(database, "external-only-term") == []


def test_reports_source_and_search_database_errors(tmp_path: Path) -> None:
    with pytest.raises(IndexingError, match="Source is not a directory"):
        index_directory(tmp_path / "missing", tmp_path / "index.db")

    result = CliRunner().invoke(main, [])
    assert result.exit_code == 2
    assert "SOURCE and --output are required" in result.output

    result = CliRunner().invoke(
        main,
        [str(tmp_path), "-o", str(tmp_path / "missing" / "index.db")],
    )
    assert result.exit_code == 1
    assert "Cannot open database" in result.output

    empty_database = tmp_path / "empty.db"
    sqlite3.connect(empty_database).close()
    with pytest.raises(IndexingError, match="does not have a full-text index"):
        search_database(empty_database, "term")


def test_reports_when_sqlite_does_not_support_fts5(
    tmp_path: Path, monkeypatch
) -> None:
    def fail_to_create_fts(connection: sqlite3.Connection) -> None:
        raise sqlite3.OperationalError("no such module: fts5")

    monkeypatch.setattr(indexer, "_create_fts_table", fail_to_create_fts)

    with pytest.raises(FtsUnavailableError, match="does not support FTS5"):
        index_directory(tmp_path, tmp_path / "index.db")
