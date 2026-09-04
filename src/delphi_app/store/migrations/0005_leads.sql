-- Domain: lead data collected by executable write tools.
-- Lead ids and proposal ids are opaque server-owned strings. Tool arguments
-- never carry either identity.

CREATE TABLE lead (
  id TEXT PRIMARY KEY,
  name TEXT CHECK (name IS NULL OR char_length(name) BETWEEN 1 AND 200),
  email TEXT CHECK (email IS NULL OR char_length(email) BETWEEN 1 AND 320),
  phone_number TEXT CHECK (phone_number IS NULL OR char_length(phone_number) BETWEEN 1 AND 64),
  product_id TEXT CHECK (product_id IS NULL OR char_length(product_id) BETWEEN 1 AND 200),
  version INTEGER NOT NULL DEFAULT 0 CHECK (version >= 0),
  created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
  updated_at TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE TABLE lead_update (
  id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
  lead_id TEXT NOT NULL REFERENCES lead(id) ON DELETE CASCADE,
  turn_id TEXT NOT NULL,
  operation TEXT NOT NULL,
  patch JSONB NOT NULL CHECK (jsonb_typeof(patch) = 'object'),
  created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
  UNIQUE (turn_id, operation)
);

CREATE INDEX idx_lead_update_lead ON lead_update (lead_id, created_at DESC);

CREATE TABLE lead_write_proposal (
  id TEXT PRIMARY KEY,
  lead_context_id TEXT NOT NULL,
  turn_id TEXT NOT NULL,
  operation TEXT NOT NULL,
  patch JSONB NOT NULL CHECK (jsonb_typeof(patch) = 'object'),
  status TEXT NOT NULL DEFAULT 'pending'
    CHECK (status IN ('pending', 'confirmed')),
  created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
  confirmed_at TIMESTAMPTZ,
  UNIQUE (turn_id, operation)
);
