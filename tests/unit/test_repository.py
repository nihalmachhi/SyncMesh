from datetime import UTC, datetime

from syncmesh.features.operation_log.factory import create_operation
from syncmesh.features.replication.protocol.hlc import HLC
from syncmesh.features.replication.protocol.messages import OpType
from syncmesh.infrastructure.sqlite.db import Database
from syncmesh.infrastructure.sqlite.repository import Repository


def make_repo(tmp_path, name):
    db = Database(str(tmp_path / f"{name}.sqlite"))
    db.initialize()
    return Repository(db, name)


def test_stock_delta_and_duplicate_delivery(tmp_path):
    a = make_repo(tmp_path, "a")
    b = make_repo(tmp_path, "b")
    item_id = a.create({"name": "Rice"}, 10)
    op = a.local(item_id, OpType.ADJUST_QUANTITY, {"delta": 5})
    assert b.receive(a.since({})[0])
    assert b.receive(op)
    assert not b.receive(op)
    assert b.items()[0]["stock"] == 15


def test_version_vector_relation():
    from syncmesh.features.replication.protocol.version_vector import CausalOrder, compare

    assert compare({"a": 2}, {"a": 1, "b": 1}) is CausalOrder.CONCURRENT


def test_operation_factory_uses_given_identity_and_causal_metadata():
    operation = create_operation(
        node_id="n",
        sequence=3,
        entity_id="item",
        op_type=OpType.SET_FIELD,
        payload={"fields": {"name": "Rice"}},
        base_vector={"n": 2},
        hlc=HLC(100, 2),
        wall_clock=datetime(2026, 1, 1, tzinfo=UTC),
    )
    assert operation.operation_id == "n:3"
    assert operation.base_vector == {"n": 2}
    assert operation.hlc == HLC(100, 2)
