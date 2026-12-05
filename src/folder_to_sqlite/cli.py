"""Command-line interface for folder-to-sqlite."""

from pathlib import Path
from typing import Optional

import click

from folder_to_sqlite.indexer import IndexingError, index_directory, search_database


@click.command()
@click.argument("arguments", nargs=-1, metavar="SOURCE [SEARCH-ARGS...]")
@click.option(
    "-o",
    "--output",
    type=click.Path(path_type=Path, dir_okay=False),
    help="SQLite database path.",
)
@click.option("--update", is_flag=True, help="Refresh changed files and remove deleted files.")
@click.pass_context
def main(
    context: click.Context,
    arguments: tuple[str, ...],
    output: Optional[Path],
    update: bool,
) -> None:
    """Index SOURCE or search with: folder-to-sqlite search DATABASE QUERY."""
    if arguments and arguments[0] == "search":
        if output is not None or update:
            raise click.UsageError("Search does not accept -o or --update.")
        if len(arguments) != 3:
            raise click.UsageError(
                "Use: folder-to-sqlite search DATABASE QUERY"
            )
        database = click.Path(
            path_type=Path, exists=True, file_okay=True, dir_okay=False
        ).convert(arguments[1], None, context)
        query = arguments[2]
        try:
            results = search_database(database, query)
        except IndexingError as error:
            raise click.ClickException(str(error)) from error
        for path, snippet in results:
            click.echo(f"{path}: {snippet}")
        return

    if len(arguments) != 1 or output is None:
        raise click.UsageError("SOURCE and --output are required.")
    source = click.Path(
        path_type=Path, exists=True, file_okay=False, dir_okay=True
    ).convert(arguments[0], None, context)
    try:
        indexed, skipped = index_directory(source, output, update=update)
    except IndexingError as error:
        raise click.ClickException(str(error)) from error
    click.echo(f"Indexed {indexed} file(s); skipped {skipped} file(s).")


if __name__ == "__main__":
    main()
