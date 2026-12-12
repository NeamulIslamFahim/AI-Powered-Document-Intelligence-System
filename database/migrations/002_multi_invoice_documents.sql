ALTER TABLE invoices DROP CONSTRAINT IF EXISTS invoices_document_id_key;
DROP INDEX IF EXISTS ix_invoices_document_id;
CREATE INDEX IF NOT EXISTS ix_invoices_document_id ON invoices (document_id);
