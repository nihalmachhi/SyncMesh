"""Pure deterministic conflict rules shared by all SQLite-backed nodes."""

import hashlib
from typing import Any

from syncmesh.features.replication.protocol.messages import Operation
from syncmesh.features.replication.protocol.version_vector import merge


def event_vector(operation: Operation) -> dict[str, int]:
    """Return an operation causal context including its own sequence dot."""
    return merge(operation.base_vector, {operation.origin_node_id: operation.origin_seq})


def operation_key(operation: Operation) -> tuple[int, int, str, str]:
    """Return the stable ordering used to choose a concurrent register winner."""
    return (
        operation.hlc.physical_ms,
        operation.hlc.logical,
        operation.origin_node_id,
        operation.operation_id,
    )


def conflict_record(current: Operation, previous: Operation, detected_at: str) -> dict[str, Any]:
    """Build the same replica-independent conflict row for an overlapping pair."""
    overlap = sorted(set(current.payload["fields"]) & set(previous.payload["fields"]))
    winner, loser = sorted((current, previous), key=operation_key, reverse=True)
    pair = "\0".join(sorted((current.operation_id, previous.operation_id))).encode()
    return {
        "conflict_id": hashlib.sha256(pair).hexdigest(),
        "entity_id": current.entity_id,
        "field": ",".join(overlap),
        "operation_ids": sorted((current.operation_id, previous.operation_id)),
        "policy": "hlc_per_field",
        "status": "OPEN",
        "resolution": {
            "winner": winner.operation_id,
            "loser": loser.operation_id,
            "winner_value": {name: winner.payload["fields"][name] for name in overlap},
            "loser_value": {name: loser.payload["fields"][name] for name in overlap},
        },
        "detected_at": detected_at,
    }
