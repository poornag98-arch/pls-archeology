from pathlib import Path

SUPPORTED_EXTENSIONS = {".sql", ".pks", ".pkb"}


def scan_directory(source_dir: str | Path) -> list[tuple[Path, str]]:
    root = Path(source_dir)
    results: list[tuple[Path, str]] = []
    for path in sorted(root.iterdir()):
        if path.is_file() and path.suffix.lower() in SUPPORTED_EXTENSIONS:
            results.append((path, path.read_text(encoding="utf-8")))
    return results
