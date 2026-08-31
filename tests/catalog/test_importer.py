from pathlib import Path

import pytest

from delphi_app.store.catalog.importer import parse_csv, price_to_centavos, sanitize_condo_fee


def _write_catalog(tmp_path: Path, rows: list[dict[str, str]]) -> Path:
    headers = [
        "_merge_key", "transaction_type", "property_type", "price_sale_brl",
        "rent_monthly_brl", "city", "state", "neighborhood", "title", "description",
        "url", "condo_fee_brl", "iptu_brl",
        "_quality_score", "_bad_flag_count", "_source_snapshot_date",
    ]
    lines = [",".join(headers)]
    lines.extend(",".join(row.get(header, "") for header in headers) for row in rows)
    path = tmp_path / "catalog.csv"
    path.write_text("\n".join(lines), encoding="utf-8")
    return path


def _row(**overrides: str) -> dict[str, str]:
    values = {
        "_merge_key": "source:1", "transaction_type": "sale",
        "property_type": "apartamento", "price_sale_brl": "261125.00",
        "rent_monthly_brl": "", "city": "Belo Horizonte", "state": "MG",
        "neighborhood": "Centro", "title": "Apartment", "description": "",
        "url": "https://example.test/source-1", "condo_fee_brl": "410.00",
        "iptu_brl": "100.00", "_quality_score": "11",
        "_bad_flag_count": "0", "_source_snapshot_date": "2026-06-04",
    }
    values.update(overrides)
    return values


def test_price_to_centavos_uses_decimal_half_up() -> None:
    assert price_to_centavos("261125.00") == 26_112_500
    assert price_to_centavos("1.005") == 101


@pytest.mark.parametrize(
    ("value", "expected"),
    [(None, 0), ("NaN", 0), ("0", 0), ("10000.00", 1_000_000), ("10001.00", 0)],
)
def test_sanitize_condo_fee_marks_absent_nonfinite_and_outlier_values_unknown(
    value: str | None, expected: int
) -> None:
    """A malformed source condominium is unknown rather than a database import failure."""
    assert sanitize_condo_fee(value, "source:1") == expected


def test_parse_csv_reads_source_date_range_and_price(tmp_path: Path) -> None:
    path = _write_catalog(tmp_path, [_row(), _row(_merge_key="source:2", _source_snapshot_date="2026-06-13")])

    parsed = parse_csv(path)

    assert parsed.rows[0].price_centavos == 26_112_500
    assert str(parsed.source_date_min) == "2026-06-04"
    assert str(parsed.source_date_max) == "2026-06-13"
    assert parsed.rejected_count == 0


def test_parse_csv_maps_detail_fields_and_counts_missing_optional_text(tmp_path: Path) -> None:
    """Detail values must survive parsing while absent URL/description remain auditable."""
    parsed = parse_csv(_write_catalog(tmp_path, [_row(url="", description="")]))
    row = parsed.rows[0]

    assert row.condo_fee_centavos == 41_000
    assert row.iptu_centavos == 10_000
    assert row.description is None
    assert row.accepts_pets is None
    assert row.accepts_fgts is None
    assert parsed.description_null_count == 1
    assert parsed.url_null_count == 1


def test_parse_csv_sanitizes_absurd_condominium_and_truncates_description(tmp_path: Path) -> None:
    """An outlier must not reach the detail tool as a believable condominium fee."""
    parsed = parse_csv(_write_catalog(tmp_path, [_row(
        condo_fee_brl="10001.00",
        description="x" * 501,
    )]))

    assert parsed.rows[0].condo_fee_centavos == 0
    assert parsed.rows[0].description == "x" * 500
    assert parsed.condo_sanitized_count == 1


def test_parse_csv_replaces_city_placeholder_neighborhood_from_description(tmp_path: Path) -> None:
    parsed = parse_csv(_write_catalog(tmp_path, [_row(
        neighborhood="Belo Horizonte",
        description="Apartamento a venda no bairro Savassi em Belo Horizonte.",
    )]))

    assert parsed.rows[0].neighborhood == "Savassi"


def test_parse_csv_replaces_city_placeholder_neighborhood_from_title_when_description_is_blank(
    tmp_path: Path,
) -> None:
    parsed = parse_csv(_write_catalog(tmp_path, [_row(
        neighborhood="Belo Horizonte",
        title="Apartamento a venda no bairro Savassi",
    )]))

    assert parsed.rows[0].neighborhood == "Savassi"


@pytest.mark.parametrize("field", ["_merge_key", "city", "state", "neighborhood"])
def test_parse_csv_rejects_blank_identity_or_location(tmp_path: Path, field: str) -> None:
    with pytest.raises(ValueError, match="must not be blank"):
        parse_csv(_write_catalog(tmp_path, [_row(**{field: ""})]))


def test_parse_csv_rejects_invalid_mode(tmp_path: Path) -> None:
    with pytest.raises(ValueError, match="transaction_type"):
        parse_csv(_write_catalog(tmp_path, [_row(transaction_type="other")]))


def test_parse_csv_quarantines_duplicate_merge_key(tmp_path: Path) -> None:
    parsed = parse_csv(_write_catalog(tmp_path, [_row(), _row(), _row(_merge_key="source:2")]))

    assert [row.merge_key for row in parsed.rows] == ["source:1", "source:2"]
    assert parsed.rejected_count == 1
    assert "Row 3: duplicate merge key 'source:1' quarantined." in parsed.warnings


def test_parse_csv_maps_blank_property_type_and_missing_price_with_warnings(tmp_path: Path) -> None:
    parsed = parse_csv(_write_catalog(tmp_path, [_row(property_type="", price_sale_brl="")]))

    assert parsed.rows[0].property_type == "outro"
    assert parsed.rows[0].price_centavos == 0
    assert len(parsed.warnings) == 2


def test_parse_csv_quarantines_rows_with_quality_flags(tmp_path: Path) -> None:
    parsed = parse_csv(_write_catalog(tmp_path, [
        _row(),
        _row(_merge_key="source:2", _bad_flag_count="1", _source_snapshot_date="2026-06-13"),
    ]))

    assert [row.merge_key for row in parsed.rows] == ["source:1"]
    assert parsed.rejected_count == 1
    assert "Row 3: quality flags quarantined the row." in parsed.warnings
    assert str(parsed.source_date_max) == "2026-06-13"


@pytest.mark.parametrize("flag_count", ["-1", "not-a-number"])
def test_parse_csv_rejects_malformed_quality_flag_count(tmp_path: Path, flag_count: str) -> None:
    with pytest.raises(ValueError, match="_bad_flag_count"):
        parse_csv(_write_catalog(tmp_path, [_row(_bad_flag_count=flag_count)]))
