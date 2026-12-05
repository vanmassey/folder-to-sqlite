# Changelog

## v0.1.0

### Added

- Added a Click-based `folder-to-sqlite` command-line interface.
- Added recursive indexing of UTF-8 text files into SQLite.
- Added SQLite FTS5 full-text search with highlighted result snippets.
- Added incremental `--update` indexing for changed, added, and deleted files.
- Added storage of relative paths, lowercase extensions, byte sizes, modification times, and file contents.
- Added clear errors for missing sources, unavailable FTS5 support, invalid databases, and database open failures.
- Added CI coverage on Python 3.9 and 3.14.

### Behavior

- Binary files, unreadable files, symbolic links, and the output database and SQLite sidecar files are skipped or excluded.
- `--update` preserves unchanged files and refreshes only changed files.
- Normal indexing rebuilds the indexed file set.
- Search terms are treated as a literal phrase.

### Requirements

- Python 3.9 or newer.
- SQLite with FTS5 enabled.
