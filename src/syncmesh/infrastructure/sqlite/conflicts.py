"""Deterministic conflict detection and review state in SQLite."""

import json
import sqlite3
from typing import Any

from syncmesh.features.conflict_resolution.rules import conflict_record, event_vector
from syncmesh.features.replication.protocol.messages import Operation, OpType
from syncmesh.features.replication.protocol.version_vector import CausalOrder, compare
from syncmesh.infrastructure.sqlite import oplog


def record_concurrent_pairs(
    connection: sqlite3.Connection, operation: Operation, detected_at: str
) -> int:
    """Record symmetric open conflict rows for every concurrent overlapping edit."""
    if operation.op_type not in (OpType.CREATE, OpType.SET_FIELD):
        return 0
    current_fields = operation.payload["fields"]
    rows = connection.execute(
        "SELECT * FROM change_log WHERE entity_id=? AND operation_id<>? "
        "AND op_type IN ('create','set_field') ORDER BY operation_id",
        (operation.entity_id, operation.operation_id),
    ).fetchall()
    added = 0
    for row in rows:
        previous = oplog.operation_from_row(row)
        overlap = set(current_fields) & set(previous.payload["fields"])
        if (
            not overlap
            or compare(event_vector(operation), event_vector(previous))
            is not CausalOrder.CONCURRENT
        ):
            continue
        record = conflict_record(operation, previous, detected_at)
        cursor = connection.execute(
            "INSERT OR IGNORE INTO conflicts(conflict_id, entity_id, field, operation_ids, "
            "policy, status, resolution, detected_at) VALUES(?,?,?,?,?,?,?,?)",
            (
                record["conflict_id"],
                record["entity_id"],
                record["field"],
                json.dumps(record["operation_ids"]),
                record["policy"],
                record["status"],
                json.dumps(record["resolution"], sort_keys=True),
                record["detected_at"],
            ),
        )
        added += cursor.rowcount
    return added


def list_all(connection: sqlite3.Connection) -> list[dict[str, Any]]:
    """Return conflict rows, newest first."""
    return [
        dict(row) for row in connection.execute("SELECT * FROM conflicts ORDER BY detected_at DESC")
    ]


def get(connection: sqlite3.Connection, conflict_id: str) -> dict[str, Any] | None:
    """Load one conflict row by its stable ID."""
    row = connection.execute(
        "SELECT * FROM conflicts WHERE conflict_id=?", (conflict_id,)
    ).fetchone()
    return dict(row) if row else None


def mark_resolved(connection: sqlite3.Connection, conflict_id: str, operation_id: str) -> bool:
    """Mark an open conflict reviewed and retain its resolution operation ID."""
    row = get(connection, conflict_id)
    if row is None or row["status"] != "OPEN":
        return False
    resolution = json.loads(row["resolution"] or "{}")
    resolution["resolution_operation_id"] = operation_id
    connection.execute(
        "UPDATE conflicts SET status='RESOLVED', resolution=? WHERE conflict_id=?",
        (json.dumps(resolution, sort_keys=True), conflict_id),
    )
    return True
