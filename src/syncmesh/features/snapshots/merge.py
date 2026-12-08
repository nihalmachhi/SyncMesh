"""Pure merge of materialized entity state received in a peer snapshot."""

from typing import Any

from syncmesh.features.inventory.apply import EntityState
from syncmesh.features.replication.protocol.messages import SnapshotEntity
from syncmesh.features.replication.protocol.version_vector import merge as merge_vectors


def _register_key(register: dict[str, Any]) -> tuple[int, int, str, str]:
    hlc = register["hlc"]
    return (
        int(hlc["physical_ms"]),
        int(hlc["logical"]),
        str(register["origin_node_id"]),
        str(register["operation_id"]),
    )


def merge_snapshot_entity(current: EntityState, incoming: SnapshotEntity) -> EntityState:
    """Merge registers, PN-counter components, tombstone, and vector monotonically."""
    registers = {name: dict(value) for name, value in current.field_registers.items()}
    for field_name, candidate in incoming.field_registers.items():
        present = registers.get(field_name)
        if present is None or _register_key(candidate) > _register_key(present):
            registers[field_name] = dict(candidate)
    counter = {node: dict(parts) for node, parts in current.pn_counter.items()}
    for node, parts in incoming.pn_counter.items():
        existing = counter.setdefault(node, {"positive": 0, "negative": 0})
        for component in ("positive", "negative"):
            existing[component] = max(existing[component], parts[component])
    tombstone = current.tombstone
    if incoming.tombstone and (
        tombstone is None or _register_key(incoming.tombstone) > _register_key(tombstone)
    ):
        tombstone = incoming.tombstone
    return EntityState(
        fields={name: register["value"] for name, register in registers.items()},
        quantity=sum(parts["positive"] - parts["negative"] for parts in counter.values()),
        is_deleted=current.is_deleted or incoming.is_deleted or tombstone is not None,
        entity_vector=merge_vectors(current.entity_vector or {}, incoming.entity_vector),
        field_registers=registers,
        pn_counter=counter,
        tombstone=tombstone,
    )
