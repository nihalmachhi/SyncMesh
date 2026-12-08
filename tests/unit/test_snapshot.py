"""Stable-prefix compaction and stale-node snapshot bootstrap."""

from syncmesh.features.inventory.apply import EntityState
from syncmesh.features.replication.protocol.messages import SnapshotEntity
from syncmesh.features.snapshots.merge import merge_snapshot_entity
from syncmesh.infrastructure.sqlite.db import Database
from syncmesh.infrastructure.sqlite.repository import Repository


def repository(tmp_path, node_id: str) -> Repository:
    """Make a fresh node for compaction checks."""
    database = Database(str(tmp_path / f"{node_id}.sqlite"))
    database.initialize()
    return Repository(database, node_id)


def test_compaction_waits_for_every_peer_and_snapshot_restores_state(tmp_path):
    """Compaction preserves the vector while a snapshot bootstraps stale peers."""
    source = repository(tmp_path, "source")
    item_id = source.create({"name": "Rice", "category": "Grain", "price": 4.25}, 8)
    source.adjust(item_id, -2)
    source.set_fields(item_id, {"name": "Brown Rice"})

    waiting = source.compact(("peer-a", "peer-b"))
    assert waiting["removed"] == 0
    assert waiting["waiting_for"] == ["peer-a", "peer-b"]

    vector = source.stats()["vector"]
    source.record_peer_vector("peer-a", vector)
    source.record_peer_vector("peer-b", vector)
    compacted = source.compact(("peer-a", "peer-b"))

    assert compacted["removed"] == 3
    assert source.stats()["vector"] == vector
    assert source.since({}) == []
    assert source.items()[0]["stock"] == 6

    stale = repository(tmp_path, "stale")
    stale.apply_snapshot(source.export_snapshot())
    assert stale.stats()["vector"] == vector
    assert stale.items() == source.items()
    assert stale.since({}) == []


def test_snapshot_entity_merge_is_monotonic_for_registers_counters_and_vector():
    current = EntityState(
        fields={"name": "Rice"},
        quantity=5,
        entity_vector={"a": 2},
        field_registers={
            "name": {
                "value": "Rice",
                "hlc": {"physical_ms": 1, "logical": 0},
                "origin_node_id": "a",
                "operation_id": "a:1",
                "vector": {"a": 1},
            }
        },
        pn_counter={"a": {"positive": 5, "negative": 0}},
    )
    incoming = SnapshotEntity(
        fields={"name": "Brown Rice"},
        quantity=7,
        is_deleted=False,
        entity_vector={"b": 1},
        field_registers={
            "name": {
                "value": "Brown Rice",
                "hlc": {"physical_ms": 2, "logical": 0},
                "origin_node_id": "b",
                "operation_id": "b:1",
                "vector": {"b": 1},
            }
        },
        pn_counter={"a": {"positive": 5, "negative": 0}, "b": {"positive": 2, "negative": 0}},
    )
    merged = merge_snapshot_entity(current, incoming)
    assert merged.fields == {"name": "Brown Rice"}
    assert merged.quantity == 7
    assert merged.entity_vector == {"a": 2, "b": 1}
