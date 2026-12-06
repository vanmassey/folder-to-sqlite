# folder-to-sqlite

[![Tests](https://github.com/vanmassey/folder-to-sqlite/actions/workflows/tests.yml/badge.svg)](https://github.com/vanmassey/folder-to-sqlite/actions/workflows/tests.yml)

`folder-to-sqlite` recursively indexes readable text files into SQLite and
lets you search their contents with SQLite FTS5.

## Installation

Requires Python 3.9 or newer and an SQLite build with FTS5 enabled.

```bash
python -m pip install .
```

To install the test dependency as well:

```bash
python -m pip install ".[test]"
```

## Usage

Create an index:

```bash
folder-to-sqlite ./notes -o notes.db
```

Refresh changed files and remove entries for files that have been deleted:

```bash
folder-to-sqlite ./notes -o notes.db --update
```

Search the indexed contents:

```bash
folder-to-sqlite search notes.db "search terms"
```

Indexing reports how many files were indexed and skipped. Search prints each
matching relative path with a short content snippet.

## Tests

Install the test extra and run the suite:

```sh
python -m pip install ".[test]"
python -m pytest
```

GitHub Actions tests on pushes and pull requests.

## Behavior and limitations

- Files are read as UTF-8. Binary files (including files containing null bytes)
  and unreadable files are skipped.
- The database stores each indexed file's relative path, lowercase extension,
  byte size, modification time, and text content.
- A normal indexing run rebuilds the indexed file set. `--update` keeps
  unchanged files, refreshes files whose size or modification time changed,
  and removes entries for files that no longer exist.
- The output database and SQLite sidecar files are excluded when they are
  inside the source directory.
- Symbolic links are not followed. This avoids traversing links outside the
  source directory; linked files are skipped.
- Search uses SQLite FTS5 and treats the query as a literal phrase. If SQLite
  does not support FTS5, indexing reports an actionable error instead of
  creating a database without search support.
- This MVP indexes file contents only; it does not extract metadata from
  formats such as PDF or Word documents.
