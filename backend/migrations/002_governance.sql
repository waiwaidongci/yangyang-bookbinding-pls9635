-- Model-version governance: lot merge lineage, approved versions, and shift orders.

CREATE TABLE lot_links (
    id uuid PRIMARY KEY,
    left_lot text NOT NULL,
    right_lot text NOT NULL,
    created_by uuid REFERENCES users(id),
    created_at timestamptz NOT NULL DEFAULT now(),
    -- A merge pair is undirected; store it once under the stable lexicographic order.
    CONSTRAINT lot_link_distinct CHECK (left_lot <> right_lot),
    CONSTRAINT lot_link_normalized CHECK (left_lot < right_lot),
    UNIQUE (left_lot, right_lot)
);

CREATE TABLE model_versions (
    id uuid PRIMARY KEY,
    label text NOT NULL UNIQUE,
    run_id uuid NOT NULL REFERENCES runs(id),
    fit_lots jsonb NOT NULL CHECK (jsonb_typeof(fit_lots) = 'array'),
    holdout_table jsonb NOT NULL CHECK (jsonb_typeof(holdout_table) = 'array'),
    holdout_coupon_count integer NOT NULL CHECK (holdout_coupon_count >= 6),
    is_current boolean NOT NULL DEFAULT false,
    created_by uuid REFERENCES users(id),
    created_at timestamptz NOT NULL DEFAULT now()
);

-- At most one version may serve production at any time.
CREATE UNIQUE INDEX model_versions_one_current
    ON model_versions (is_current) WHERE is_current;

CREATE TABLE production_orders (
    id uuid PRIMARY KEY,
    shift_key text NOT NULL UNIQUE,
    version_id uuid NOT NULL REFERENCES model_versions(id),
    run_id uuid NOT NULL REFERENCES runs(id),
    capacity integer NOT NULL CHECK (capacity BETWEEN 0 AND 500),
    panel_status text NOT NULL CHECK (panel_status IN ('promote','retain','suspended')),
    snapshot jsonb NOT NULL,
    created_by uuid REFERENCES users(id),
    created_at timestamptz NOT NULL DEFAULT now()
);

CREATE INDEX lot_links_created ON lot_links (created_at, id);
CREATE INDEX model_versions_created ON model_versions (created_at, id);
CREATE INDEX production_orders_created ON production_orders (created_at, id);
