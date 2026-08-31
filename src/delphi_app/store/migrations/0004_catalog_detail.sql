-- Add fields needed only after a catalog search resolves stable property IDs.
-- Existing 0003 columns such as bathrooms, suites, and url deliberately stay
-- untouched: migrations are forward-only and checksum guarded.

ALTER TABLE catalog_properties
  ADD COLUMN condo_fee_centavos BIGINT NOT NULL DEFAULT 0 CHECK (condo_fee_centavos >= 0),
  ADD COLUMN iptu_centavos BIGINT NOT NULL DEFAULT 0 CHECK (iptu_centavos >= 0),
  ADD COLUMN description TEXT,
  ADD COLUMN accepts_pets BOOLEAN,
  ADD COLUMN accepts_fgts BOOLEAN;
