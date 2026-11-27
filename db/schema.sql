-- PO approval tool: database schema (Postgres on Supabase).
-- Safe to re-run: every statement is IF NOT EXISTS / OR REPLACE, so a second run changes nothing.
-- There is no migration tool: to change an existing table, run scripts/init_db.py --reset (wipes all data).

-- People who can log in. Roles are two flags; lead1 has both.
CREATE TABLE IF NOT EXISTS users (
    id            bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    username      text NOT NULL,
    password_hash text NOT NULL,                               -- bcrypt, starts with $2b$
    is_creator    boolean NOT NULL DEFAULT false,
    is_approver   boolean NOT NULL DEFAULT false,
    -- Copied into the session cookie at login. Logout adds 1, which invalidates every cookie
    -- issued before, on every device, even copies of the cookie.
    session_version integer NOT NULL DEFAULT 0,
    created_at    timestamptz NOT NULL DEFAULT now(),
    CONSTRAINT username_unique     UNIQUE (username),
    CONSTRAINT username_normalized CHECK (username = lower(btrim(username)) AND username <> ''),
    CONSTRAINT user_has_a_role     CHECK (is_creator OR is_approver)
);

-- One row per PO. Header fields can be empty while the PO is a DRAFT; the app's checks block submit.
CREATE TABLE IF NOT EXISTS purchase_orders (
    id                bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    po_number         text,                                    -- NULL until known (unreadable PDF)
    po_date           date,
    vendor_name       text,
    document_total    numeric(14,2),                           -- the total printed on the PO
    status            text NOT NULL DEFAULT 'DRAFT',
    created_by        bigint NOT NULL REFERENCES users (id),
    extraction_method text NOT NULL,
    pdf_path          text NOT NULL,                           -- object key in the storage bucket
    pdf_filename      text NOT NULL,                           -- name of the file the user uploaded
    created_at        timestamptz NOT NULL DEFAULT now(),
    updated_at        timestamptz NOT NULL DEFAULT now(),
    -- Duplicates are stopped here, whoever created the other PO. NULLs don't clash with each other.
    CONSTRAINT po_number_unique     UNIQUE (po_number),
    CONSTRAINT po_number_normalized CHECK (po_number = upper(btrim(po_number)) AND po_number <> ''),
    CONSTRAINT po_status_valid      CHECK (status IN ('DRAFT', 'SUBMITTED', 'APPROVED', 'REJECTED')),
    CONSTRAINT po_extraction_valid  CHECK (extraction_method IN ('text_layer', 'manual'))
);

-- Line items of a PO, in order. Values can be empty in a DRAFT, but never zero or negative.
CREATE TABLE IF NOT EXISTS line_items (
    id          bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    po_id       bigint NOT NULL REFERENCES purchase_orders (id) ON DELETE CASCADE,
    line_no     integer NOT NULL,
    sku         text,
    description text,
    quantity    numeric(12,3),
    unit_price  numeric(14,4),                                 -- 4 places: packaging can cost Rs. 0.355
    line_total  numeric(14,2),
    CONSTRAINT line_no_unique           UNIQUE (po_id, line_no),
    CONSTRAINT line_quantity_positive   CHECK (quantity IS NULL OR quantity > 0),
    CONSTRAINT line_unit_price_positive CHECK (unit_price IS NULL OR unit_price > 0)
);

-- Action history: who did what to which PO, and when (database server time). Append-only.
CREATE TABLE IF NOT EXISTS po_actions (
    id          bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    po_id       bigint NOT NULL REFERENCES purchase_orders (id),   -- no cascade: a PO with history can't be deleted
    actor_id    bigint NOT NULL REFERENCES users (id),
    action      text NOT NULL,
    from_status text,                                          -- NULL for CREATE
    to_status   text NOT NULL,
    remark      text,
    created_at  timestamptz NOT NULL DEFAULT now(),
    CONSTRAINT action_valid        CHECK (action IN ('CREATE', 'SUBMIT', 'RESUBMIT', 'APPROVE', 'REJECT')),
    CONSTRAINT action_statuses_valid CHECK (
        (from_status IS NULL OR from_status IN ('DRAFT', 'SUBMITTED', 'APPROVED', 'REJECTED'))
        AND to_status IN ('DRAFT', 'SUBMITTED', 'APPROVED', 'REJECTED')),
    -- A rejection must say why: the remark needs at least one non-whitespace character.
    CONSTRAINT reject_needs_reason CHECK (action <> 'REJECT' OR coalesce(remark, '') ~ '\S')
);

CREATE INDEX IF NOT EXISTS po_actions_po_id_idx ON po_actions (po_id);   -- PO page loads history by PO

-- Append-only, enforced by the database itself: any UPDATE, DELETE or TRUNCATE on po_actions fails,
-- even from a SQL console. (DROP TABLE, used only by init_db.py --reset, is not affected.)
CREATE OR REPLACE FUNCTION po_actions_append_only() RETURNS trigger
LANGUAGE plpgsql
SET search_path = ''   -- fixed search path, as Supabase's security advisor recommends
AS $$
BEGIN
    RAISE EXCEPTION 'po_actions is append-only: % is not allowed', TG_OP;
END;
$$;

CREATE OR REPLACE TRIGGER po_actions_no_update_delete
    BEFORE UPDATE OR DELETE ON po_actions
    FOR EACH ROW EXECUTE FUNCTION po_actions_append_only();

CREATE OR REPLACE TRIGGER po_actions_no_truncate
    BEFORE TRUNCATE ON po_actions
    FOR EACH STATEMENT EXECUTE FUNCTION po_actions_append_only();

-- Supabase publishes every table in the public schema through its REST API. Row level security with
-- no policies blocks that API completely. Our app connects as the tables' owner, which RLS skips.
ALTER TABLE users           ENABLE ROW LEVEL SECURITY;
ALTER TABLE purchase_orders ENABLE ROW LEVEL SECURITY;
ALTER TABLE line_items      ENABLE ROW LEVEL SECURITY;
ALTER TABLE po_actions      ENABLE ROW LEVEL SECURITY;
