"""CLI wiring and refusal behavior for the catalog importer."""

from __future__ import annotations

from pathlib import Path
from types import SimpleNamespace

from delphi_app import cli


def _write_catalog(path: Path) -> None:
    path.write_text(
        "_merge_key,transaction_type,property_type,price_sale_brl,rent_monthly_brl,"
        "city,state,neighborhood,title,_quality_score,_bad_flag_count,_source_snapshot_date\n"
        "source:1,sale,apartamento,100.00,,Belo Horizonte,MG,Centro,Apartment,11,0,2026-06-04\n",
        encoding="utf-8",
    )


def test_catalog_import_is_an_explicit_subcommand() -> None:
    args = cli.build_parser().parse_args(["catalog", "import", "--csv", "catalog.csv"])

    assert args.cmd == "catalog"
    assert args.catalog_cmd == "import"
    assert args.csv == "catalog.csv"


def test_catalog_import_refuses_without_postgresql_after_validating_input(
    tmp_path: Path, monkeypatch, capsys
) -> None:
    csv_path = tmp_path / "catalog.csv"
    _write_catalog(csv_path)
    monkeypatch.setattr(
        cli,
        "_runtime",
        lambda: SimpleNamespace(settings=SimpleNamespace(enabled=False)),
    )

    code = cli.cmd_catalog_import(SimpleNamespace(csv=str(csv_path)))

    assert code == 1
    assert "DELPHI_DATABASE_URL is not set" in capsys.readouterr().err


def test_catalog_import_requires_an_absolute_path_before_parsing_or_database(
    monkeypatch, capsys
) -> None:
    monkeypatch.setattr(cli, "_runtime", lambda: (_ for _ in ()).throw(AssertionError()))

    code = cli.cmd_catalog_import(SimpleNamespace(csv="catalog.csv"))

    assert code == 1
    assert "path must be absolute" in capsys.readouterr().err


def test_catalog_import_rejects_invalid_input_before_building_runtime(
    tmp_path: Path, monkeypatch, capsys
) -> None:
    csv_path = tmp_path / "catalog.csv"
    csv_path.write_text("not,a,catalog\n", encoding="utf-8")
    monkeypatch.setattr(cli, "_runtime", lambda: (_ for _ in ()).throw(AssertionError()))

    code = cli.cmd_catalog_import(SimpleNamespace(csv=str(csv_path)))

    assert code == 1
    assert "Catalog CSV validation failed" in capsys.readouterr().err


def test_catalog_import_sanitizes_repository_failure(tmp_path: Path, monkeypatch, capsys) -> None:
    csv_path = tmp_path / "catalog.csv"
    _write_catalog(csv_path)

    class _Runtime:
        settings = SimpleNamespace(enabled=True)

        async def start(self):
            return SimpleNamespace(state="ready", reason=None)

        def database(self):
            return object()

        async def stop(self):
            return None

    class _FailingRepository:
        def __init__(self, _database) -> None:
            pass

        async def import_snapshot(self, *_args, **_kwargs):
            raise RuntimeError("postgresql://user:secret@example.test/catalog")

    from delphi_app.store.catalog import postgres

    monkeypatch.setattr(cli, "_runtime", _Runtime)
    monkeypatch.setattr(postgres, "PgCatalogRepository", _FailingRepository)

    code = cli.cmd_catalog_import(SimpleNamespace(csv=str(csv_path)))

    assert code == 1
    error = capsys.readouterr().err
    assert "Catalog import failed" in error
    assert "secret" not in error
    assert "postgresql://" not in error


def test_entrypoint_routes_catalog_to_the_cli(monkeypatch) -> None:
    import delphi_app.__main__ as entrypoint
    import delphi_app.cli as command_line

    received: dict[str, list[str]] = {}

    def fake_main(argv: list[str]) -> int:
        received["argv"] = argv
        return 0

    monkeypatch.setattr(command_line, "main", fake_main)
    monkeypatch.setattr(entrypoint.sys, "argv", ["delphi", "catalog", "import", "--csv", "x.csv"])

    assert entrypoint.main() == 0
    assert received["argv"] == ["catalog", "import", "--csv", "x.csv"]
