"""Thin inventory HTTP endpoints."""

from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException

from syncmesh.application.services.inventory import InventoryItemNotFound, InventoryService
from syncmesh.interfaces.rest_api.deps import get_inventory_service
from syncmesh.interfaces.rest_api.schemas import FieldUpdate, ItemInput, QuantityChange

router = APIRouter(tags=["items"])


def _not_found(error: InventoryItemNotFound) -> HTTPException:
    return HTTPException(404, "Item not found")


@router.get("/items")
def list_items(service: Annotated[InventoryService, Depends(get_inventory_service)]) -> dict:
    """List visible inventory items."""
    return {"items": service.list_items()}


@router.post("/items", status_code=201)
def create_item(
    body: ItemInput, service: Annotated[InventoryService, Depends(get_inventory_service)]
) -> dict:
    """Create an inventory item and return its current representation."""
    return service.create_item(
        {"name": body.name, "category": body.category, "price": body.price}, body.quantity
    )


@router.patch("/items/{item_id}")
def update_item(
    item_id: str,
    body: FieldUpdate,
    service: Annotated[InventoryService, Depends(get_inventory_service)],
) -> dict:
    """Update fields on an existing item."""
    try:
        return service.update_fields(item_id, body.fields)
    except InventoryItemNotFound as error:
        raise _not_found(error) from error


@router.post("/items/{item_id}/quantity")
def adjust_quantity(
    item_id: str,
    body: QuantityChange,
    service: Annotated[InventoryService, Depends(get_inventory_service)],
) -> dict:
    """Apply a signed stock adjustment."""
    try:
        return service.adjust_quantity(item_id, body.delta)
    except InventoryItemNotFound as error:
        raise _not_found(error) from error


@router.delete("/items/{item_id}", status_code=204)
def delete_item(
    item_id: str, service: Annotated[InventoryService, Depends(get_inventory_service)]
) -> None:
    """Delete an item by writing its tombstone operation."""
    try:
        service.delete_item(item_id)
    except InventoryItemNotFound as error:
        raise _not_found(error) from error
