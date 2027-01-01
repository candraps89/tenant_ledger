-- A firm owns its users and clients. Composite keys keep references inside that firm.
CREATE TABLE IF NOT EXISTS firms (
 id INTEGER PRIMARY KEY, name TEXT NOT NULL UNIQUE,
 created_at TEXT DEFAULT CURRENT_TIMESTAMP
);
-- A globally unique key digest resolves one user. Usernames are local to a firm.
CREATE TABLE IF NOT EXISTS users (
 id INTEGER PRIMARY KEY, firm_id INTEGER NOT NULL REFERENCES firms,
 username TEXT NOT NULL, api_key_hash TEXT NOT NULL UNIQUE,
 role TEXT NOT NULL CHECK(role IN ('admin','advisor','support')),
 is_active INTEGER NOT NULL DEFAULT 1, created_at TEXT DEFAULT CURRENT_TIMESTAMP,
 UNIQUE(firm_id,id), UNIQUE(firm_id,username)
);
-- Store only an opaque client reference. Two firms may use the same reference.
CREATE TABLE IF NOT EXISTS clients (
 id INTEGER PRIMARY KEY, firm_id INTEGER NOT NULL REFERENCES firms,
 client_ref TEXT NOT NULL, created_at TEXT DEFAULT CURRENT_TIMESTAMP,
 UNIQUE(firm_id,id), UNIQUE(firm_id,client_ref)
);
-- Each upload has an independent batch, including retries of the same workbook.
CREATE TABLE IF NOT EXISTS import_batches (
 id INTEGER PRIMARY KEY, firm_id INTEGER NOT NULL REFERENCES firms,
 uploaded_by INTEGER NOT NULL, filename TEXT NOT NULL, source TEXT NOT NULL,
 total_rows INTEGER DEFAULT 0, accepted_rows INTEGER DEFAULT 0,
 rejected_rows INTEGER DEFAULT 0, duplicate_rows INTEGER DEFAULT 0,
 created_at TEXT DEFAULT CURRENT_TIMESTAMP, UNIQUE(firm_id,id),
 FOREIGN KEY(firm_id,uploaded_by) REFERENCES users(firm_id,id)
);
-- Preserve each input row's outcome even when it produces no financial movement.
CREATE TABLE IF NOT EXISTS import_rows (
 id INTEGER PRIMARY KEY, firm_id INTEGER NOT NULL, batch_id INTEGER NOT NULL,
 row_number INTEGER NOT NULL, external_id TEXT, status TEXT NOT NULL
 CHECK(status IN ('ACCEPTED','REJECTED','DUPLICATE')),
 error_code TEXT, error_message TEXT, UNIQUE(firm_id,id), UNIQUE(batch_id,row_number),
 FOREIGN KEY(firm_id,batch_id) REFERENCES import_batches(firm_id,id)
);
-- Store one positive amount for one client. The view below derives the direction.
CREATE TABLE IF NOT EXISTS transactions (
 id INTEGER PRIMARY KEY, firm_id INTEGER NOT NULL, client_id INTEGER NOT NULL,
 -- A manual entry has no import row. A worksheet row can create at most one entry.
 import_row_id INTEGER UNIQUE, source TEXT NOT NULL, external_id TEXT NOT NULL,
 transaction_type TEXT NOT NULL CHECK(transaction_type IN
 ('DEPOSIT','WITHDRAWAL','FEE','TRANSFER_IN','TRANSFER_OUT')),
 amount_minor INTEGER NOT NULL CHECK(typeof(amount_minor)='integer' AND amount_minor>0),
 currency TEXT NOT NULL CHECK(currency IN ('USD','EUR','GBP','IDR','JPY')),
 -- Effective date drives financial reports. Creation time records when the write
 -- occurred.
 effective_date TEXT NOT NULL, created_by INTEGER NOT NULL,
 reversal_of_id INTEGER, reversal_reason TEXT, created_at TEXT DEFAULT CURRENT_TIMESTAMP,
 -- Block duplicate source IDs within a firm and allow only one reversal per original.
 -- SQLite allows multiple NULL reversal links.
 UNIQUE(firm_id,id), UNIQUE(firm_id,source,external_id), UNIQUE(firm_id,reversal_of_id),
 -- Every linked record must belong to the transaction's firm.
 FOREIGN KEY(firm_id,client_id) REFERENCES clients(firm_id,id),
 FOREIGN KEY(firm_id,created_by) REFERENCES users(firm_id,id),
 FOREIGN KEY(firm_id,import_row_id) REFERENCES import_rows(firm_id,id),
 FOREIGN KEY(firm_id,reversal_of_id) REFERENCES transactions(firm_id,id),
 -- Reserve the internal source and mandatory reason for reversal entries.
 CHECK((reversal_of_id IS NULL AND reversal_reason IS NULL AND source!='@reversal')
 OR (reversal_of_id IS NOT NULL AND reversal_reason IS NOT NULL AND source='@reversal'))
);
-- Reject reversals that point to another reversal or change the financial details.
CREATE TRIGGER IF NOT EXISTS validate_reversal BEFORE INSERT ON transactions
WHEN NEW.reversal_of_id IS NOT NULL AND NOT EXISTS (
 SELECT 1 FROM transactions WHERE firm_id=NEW.firm_id AND id=NEW.reversal_of_id
 AND reversal_of_id IS NULL AND client_id=NEW.client_id AND amount_minor=NEW.amount_minor
 AND currency=NEW.currency AND transaction_type=NEW.transaction_type
)
BEGIN SELECT RAISE(ABORT,'invalid reversal'); END;
-- Record the actor and target for each event. Startup installs the history protection
-- triggers.
CREATE TABLE IF NOT EXISTS audit_logs (
 id INTEGER PRIMARY KEY, firm_id INTEGER NOT NULL, user_id INTEGER NOT NULL,
 action TEXT NOT NULL, entity_type TEXT NOT NULL, entity_id INTEGER NOT NULL,
 details TEXT NOT NULL, created_at TEXT DEFAULT CURRENT_TIMESTAMP,
 FOREIGN KEY(firm_id,user_id) REFERENCES users(firm_id,id)
);
-- Match the firm and client filters before scanning by date. IDs break timestamp ties.
CREATE INDEX IF NOT EXISTS history ON transactions(firm_id,client_id,effective_date,id);
CREATE INDEX IF NOT EXISTS audit_time ON audit_logs(firm_id,created_at,id);
-- Apply direction once, then invert it for reversals. All balance and summary queries
-- use this rule.
CREATE VIEW IF NOT EXISTS ledger_entries AS
 SELECT *, amount_minor *
 CASE WHEN transaction_type IN ('DEPOSIT','TRANSFER_IN') THEN 1 ELSE -1 END *
 CASE WHEN reversal_of_id IS NULL THEN 1 ELSE -1 END AS signed_amount_minor
 FROM transactions;
