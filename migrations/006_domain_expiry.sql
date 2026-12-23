-- Optional registrar date supplied by the operator who verified the target.
ALTER TABLE sentinel.approved_targets ADD COLUMN domain_expires_at timestamptz;
