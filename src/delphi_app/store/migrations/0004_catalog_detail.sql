-- Campos consultivos carregados somente depois que a busca resolve um imóvel.

ALTER TABLE catalog_properties
  ADD COLUMN condo_fee_centavos BIGINT NOT NULL DEFAULT 0 CHECK (condo_fee_centavos >= 0),
  ADD COLUMN iptu_centavos BIGINT NOT NULL DEFAULT 0 CHECK (iptu_centavos >= 0),
  ADD COLUMN description TEXT,
  ADD COLUMN accepts_pets BOOLEAN,
  ADD COLUMN accepts_fgts BOOLEAN;
