import csv
from pathlib import Path

from delphi_app.store.catalog.importer import parse_csv, price_to_centavos


HEADERS = [
    "_merge_key", "transaction_type", "property_type", "price_sale_brl",
    "rent_monthly_brl", "city", "state", "neighborhood", "title", "description",
    "url", "condo_fee_brl", "iptu_brl", "area_m2", "bedrooms", "bathrooms",
    "suites", "parking_spaces", "_quality_score", "_bad_flag_count",
    "_source_snapshot_date",
]


def _catalog(tmp_path: Path, **overrides: str) -> Path:
    row = {
        "_merge_key": "source:1", "transaction_type": "sale",
        "property_type": "apartamento", "price_sale_brl": "477900.00",
        "rent_monthly_brl": "", "city": "Salvador", "state": "BA",
        "neighborhood": "Salvador",
        "title": "Apartamento 3 quartos à venda, Colégio Batista - Belo Horizonte, MG - 68m² - ID 1",
        "description": "", "url": "https://example.test/1", "condo_fee_brl": "500",
        "iptu_brl": "100", "area_m2": "68", "bedrooms": "3", "bathrooms": "2",
        "suites": "1", "parking_spaces": "1", "_quality_score": "10",
        "_bad_flag_count": "0", "_source_snapshot_date": "2026-06-04",
    }
    row.update(overrides)
    path = tmp_path / "catalog.csv"
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=HEADERS)
        writer.writeheader()
        writer.writerow(row)
    return path


def test_title_location_wins_and_corrections_are_audited(tmp_path: Path) -> None:
    parsed = parse_csv(_catalog(tmp_path))
    property_ = parsed.rows[0]
    assert (property_.city, property_.state, property_.neighborhood) == (
        "Belo Horizonte", "MG", "Colégio Batista"
    )
    assert parsed.location_corrected_count == 1
    assert parsed.city_corrected_count == 1
    assert parsed.state_corrected_count == 1
    assert parsed.neighborhood_corrected_count == 1
    assert any("title corrected city" in warning for warning in parsed.warnings)


def test_explicit_title_neighborhood_fixes_city_placeholder(tmp_path: Path) -> None:
    parsed = parse_csv(_catalog(
        tmp_path, city="Belo Horizonte", state="MG", neighborhood="Belo Horizonte",
        title="Apartamento com 3 quartos à venda no bairro Colégio Batista, 68m²",
    ))
    assert parsed.rows[0].neighborhood == "Colégio Batista"
    assert parsed.neighborhood_corrected_count == 1


def test_money_is_converted_without_float_rounding(tmp_path: Path) -> None:
    assert price_to_centavos("1.005") == 101
    parsed = parse_csv(_catalog(tmp_path))
    assert parsed.rows[0].price_centavos == 47_790_000
