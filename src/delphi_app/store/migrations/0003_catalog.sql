-- Immutable property-catalog imports.
--
-- An import first creates a `staging` snapshot.  The importer inserts every
-- accepted listing in the same transaction, retires the previous `active`
-- snapshot, and finally activates the new one.  Historical snapshots remain
-- available for audit; queries join only the single active snapshot.

CREATE TABLE catalog_snapshots (
  id              BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
  status          TEXT NOT NULL CHECK (status IN ('staging', 'active', 'retired')),
  csv_path        TEXT NOT NULL,
  csv_hash        CHAR(64) NOT NULL CHECK (csv_hash ~ '^[0-9a-f]{64}$'),
  source_date_min DATE NOT NULL,
  source_date_max DATE NOT NULL,
  imported_at     TIMESTAMPTZ NOT NULL DEFAULT now(),
  row_count       INTEGER NOT NULL DEFAULT 0 CHECK (row_count >= 0),
  rejected_count  INTEGER NOT NULL DEFAULT 0 CHECK (rejected_count >= 0),
  notes           TEXT,
  CHECK (source_date_min <= source_date_max)
);

-- There can be at most one snapshot visible to the catalog search.  The
-- predicate is deliberately a literal: PostgreSQL disallows subqueries in a
-- partial-index predicate.
CREATE UNIQUE INDEX uq_catalog_snapshot_active
  ON catalog_snapshots (status)
  WHERE status = 'active';

CREATE TABLE catalog_properties (
  id              BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
  snapshot_id     BIGINT NOT NULL REFERENCES catalog_snapshots(id) ON DELETE RESTRICT,
  merge_key       TEXT NOT NULL,
  transaction_type TEXT NOT NULL CHECK (transaction_type IN ('sale', 'rent')),
  property_type   TEXT NOT NULL CHECK (
    property_type IN ('apartamento', 'casa', 'cobertura', 'outro')
  ),
  price_centavos  BIGINT NOT NULL DEFAULT 0 CHECK (price_centavos >= 0),
  area_m2         NUMERIC,
  bedrooms        INTEGER CHECK (bedrooms IS NULL OR bedrooms >= 0),
  bathrooms       INTEGER CHECK (bathrooms IS NULL OR bathrooms >= 0),
  suites          INTEGER CHECK (suites IS NULL OR suites >= 0),
  parking_spaces  INTEGER CHECK (parking_spaces IS NULL OR parking_spaces >= 0),
  city            TEXT NOT NULL,
  state           TEXT NOT NULL,
  neighborhood    TEXT NOT NULL,
  title           TEXT NOT NULL,
  url             TEXT,
  quality_score   NUMERIC NOT NULL,
  UNIQUE (snapshot_id, merge_key)
);

-- Every catalog search starts from its active snapshot and then filters these
-- dimensions.  A title/trigram index is intentionally deferred until a
-- production benchmark justifies its maintenance cost.
CREATE INDEX idx_catalog_properties_browse
  ON catalog_properties (
    snapshot_id, transaction_type, quality_score DESC, price_centavos ASC, id ASC
  );

CREATE INDEX idx_catalog_properties_city
  ON catalog_properties (snapshot_id, lower(city));

CREATE INDEX idx_catalog_properties_neighborhood
  ON catalog_properties (snapshot_id, lower(neighborhood));

CREATE INDEX idx_catalog_properties_type_bedrooms
  ON catalog_properties (snapshot_id, transaction_type, property_type, bedrooms);
