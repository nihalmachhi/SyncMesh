"""Construct immutable operations after the repository allocates a sequence."""

from datetime import datetime
from typing import Any

from syncmesh.features.replication.protocol.hlc import HLC
from syncmesh.features.replication.protocol.messages import Operation, OpType


def create_operation(
    *,
    node_id: str,
    sequence: int,
    entity_id: str,
    op_type: OpType,
    payload: dict[str, Any],
    base_vector: dict[str, int],
    hlc: HLC,
    wall_clock: datetime,
) -> Operation:
    """Build a validated operation without allocating IDs or performing I/O."""
    return Operation(
        operation_id=f"{node_id}:{sequence}",
        origin_node_id=node_id,
        origin_seq=sequence,
        entity_id=entity_id,
        op_type=op_type,
        payload=payload,
        base_vector=base_vector,
        hlc=hlc,
        wall_clock=wall_clock,
    )
