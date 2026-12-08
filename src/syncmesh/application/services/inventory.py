"""Inventory use cases independent of HTTP request and response handling."""

from typing import Any, Protocol


class InventoryItemNotFound(Exception):
    """Raised when a mutation targets an invisible or absent item."""


class InventoryRepository(Protocol):
    """Persistence capabilities required by inventory use cases."""

    def items(self) -> list[dict[str, Any]]: ...

    def create(self, fields: dict[str, Any], quantity: int = 0) -> str: ...

    def get_item(self, entity_id: str) -> dict[str, Any] | None: ...

    def set_fields(self, entity_id: str, fields: dict[str, Any]) -> Any: ...

    def adjust(self, entity_id: str, delta: int) -> Any: ...

    def delete(self, entity_id: str) -> Any: ...


class InventoryService:
    """Coordinate inventory queries and mutations through the node repository."""

    def __init__(self, repository: InventoryRepository) -> None:
        self.repository = repository

    def list_items(self) -> list[dict[str, Any]]:
        return self.repository.items()

    def create_item(self, fields: dict[str, Any], quantity: int = 0) -> dict[str, Any]:
        item_id = self.repository.create(fields, quantity)
        return self.repository.get_item(item_id) or {}

    def update_fields(self, item_id: str, fields: dict[str, Any]) -> dict[str, Any]:
        self._require_item(item_id)
        self.repository.set_fields(item_id, fields)
        return self.repository.get_item(item_id) or {}

    def adjust_quantity(self, item_id: str, delta: int) -> dict[str, Any]:
        self._require_item(item_id)
        self.repository.adjust(item_id, delta)
        return self.repository.get_item(item_id) or {}

    def delete_item(self, item_id: str) -> None:
        self._require_item(item_id)
        self.repository.delete(item_id)

    def _require_item(self, item_id: str) -> None:
        if self.repository.get_item(item_id) is None:
            raise InventoryItemNotFound(item_id)
