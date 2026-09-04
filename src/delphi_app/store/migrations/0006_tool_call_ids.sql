ALTER TABLE tool_call ADD COLUMN call_id TEXT;

CREATE INDEX idx_tool_call_call_id
    ON tool_call (call_id)
    WHERE call_id IS NOT NULL;
