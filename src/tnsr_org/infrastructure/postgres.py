from collections.abc import Mapping

from psycopg import Connection
from psycopg.rows import TupleRow, class_row

from tnsr_org.application.interfaces import OrgRepository
from tnsr_org.domain.models import Employee, ImportResult, OrgNode


class PostgresOrgRepository(OrgRepository):
    """Store organization snapshots and look up employees in PostgreSQL."""

    def __init__(self, conn: Connection[TupleRow]) -> None:
        """Use the connection for the current unit of work."""
        self._conn = conn

    def sync_snapshot(self, nodes: Mapping[int, OrgNode]) -> ImportResult:
        """Lock the table and apply changes from a complete snapshot."""
        with self._conn.cursor() as cursor:
            cursor.execute(
                "LOCK TABLE tnsr.org_nodes IN SHARE ROW EXCLUSIVE MODE"
            )
            cursor.execute(
                "SELECT id, parent_id, name, node_type FROM tnsr.org_nodes"
            )
            current = {
                node_id: (parent_id, name, node_type)
                for node_id, parent_id, name, node_type in cursor
            }

            inserted: list[tuple[int | None, str, int, int]] = []
            updated: list[tuple[int | None, str, int, int]] = []
            for node_id, node in nodes.items():
                values = (node.parent_id, node.name, int(node.node_type))
                previous = current.pop(node_id, None)
                if previous is None:
                    inserted.append((*values, node_id))
                elif values != previous:
                    updated.append((*values, node_id))

            if inserted:
                cursor.executemany(
                    """
                    INSERT INTO tnsr.org_nodes (parent_id, name, node_type, id)
                    VALUES (%s, %s, %s, %s)
                    """,
                    inserted,
                )
            if updated:
                cursor.executemany(
                    """
                    UPDATE tnsr.org_nodes
                       SET parent_id = %s, name = %s, node_type = %s
                     WHERE id = %s
                    """,
                    updated,
                )
            if current:
                cursor.execute(
                    "DELETE FROM tnsr.org_nodes WHERE id = ANY(%s)",
                    (list(current),),
                )

        return ImportResult(len(inserted), len(updated), len(current))

    def list_office_employees(self, employee_id: int) -> list[Employee]:
        """Return office employees in ID order."""
        with self._conn.cursor(row_factory=class_row(Employee)) as cursor:
            cursor.execute(
                """
                WITH 
           RECURSIVE ancestors (id, parent_id, node_type)
                  AS (SELECT id
                           , parent_id
                           , node_type
                        FROM tnsr.org_nodes
                       WHERE id = %s 
                         AND node_type = 3

                       UNION

                      SELECT parent.id
                           , parent.parent_id
                           , parent.node_type
                        FROM ancestors                  AS child
                        JOIN tnsr.org_nodes             AS parent
                          ON parent.id = child.parent_id)
                   , office_tree (id) 
                  AS (SELECT id
                        FROM ancestors
                       WHERE node_type = 1

                       UNION

                      SELECT child.id
                        FROM office_tree                  AS parent
                        JOIN tnsr.org_nodes               AS child 
                          ON child.parent_id = parent.id)
              SELECT node.id
                   , node.name
                FROM office_tree
                JOIN tnsr.org_nodes           AS node 
                  ON node.id = office_tree.id
               WHERE node.node_type = 3
               ORDER BY node.id
                """,
                (employee_id,),
            )
            return cursor.fetchall()
