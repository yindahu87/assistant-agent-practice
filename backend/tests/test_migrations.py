from pathlib import Path


def test_alembic_configuration_exists() -> None:
    backend_root = Path(__file__).resolve().parents[1]

    assert (backend_root / "alembic.ini").exists()
    assert (backend_root / "migrations" / "env.py").exists()
