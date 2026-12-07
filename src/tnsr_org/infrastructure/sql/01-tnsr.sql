CREATE SCHEMA IF NOT EXISTS tnsr;

CREATE TABLE IF NOT EXISTS tnsr.org_nodes (
    id        INTEGER PRIMARY KEY,
    parent_id INTEGER REFERENCES tnsr.org_nodes (id) DEFERRABLE INITIALLY DEFERRED,
    name      TEXT     NOT NULL,
    node_type SMALLINT NOT NULL CHECK (node_type IN (1, 2, 3)),
                                CONSTRAINT org_nodes_id_positive CHECK (id > 0),
                                CHECK ((node_type = 1) = (parent_id IS NULL)),
                                CHECK (parent_id IS DISTINCT FROM id)
);

CREATE INDEX IF NOT EXISTS org_nodes_parent_id_idx
    ON tnsr.org_nodes (parent_id);
