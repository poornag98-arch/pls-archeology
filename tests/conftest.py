"""Shared pytest fixtures for all test layers."""

from pathlib import Path
import pytest

FIXTURES_DIR = Path(__file__).parent / "fixtures"


@pytest.fixture(scope="session")
def fixtures_dir() -> Path:
    return FIXTURES_DIR


@pytest.fixture(scope="session")
def sql_files(fixtures_dir: Path) -> dict[str, str]:
    """Return a mapping of filename → raw SQL text for every fixture file."""
    return {
        p.name: p.read_text(encoding="utf-8")
        for p in sorted(fixtures_dir.glob("*.sql"))
        + sorted(fixtures_dir.glob("*.pks"))
        + sorted(fixtures_dir.glob("*.pkb"))
    }


# Individual named fixtures — handy for focused tests.

@pytest.fixture(scope="session")
def sql_archive_proc(fixtures_dir: Path) -> str:
    return (fixtures_dir / "archive_old_orders.sql").read_text(encoding="utf-8")


@pytest.fixture(scope="session")
def sql_pkg_spec(fixtures_dir: Path) -> str:
    return (fixtures_dir / "pkg_order_mgmt.pks").read_text(encoding="utf-8")


@pytest.fixture(scope="session")
def sql_pkg_body(fixtures_dir: Path) -> str:
    return (fixtures_dir / "pkg_order_mgmt.pkb").read_text(encoding="utf-8")


@pytest.fixture(scope="session")
def sql_trigger(fixtures_dir: Path) -> str:
    return (fixtures_dir / "trg_orders_audit.sql").read_text(encoding="utf-8")
