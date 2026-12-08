"""Request-scoped accessors for services owned by the application."""

from fastapi import Request

from syncmesh.application.services.inventory import InventoryService
from syncmesh.features.peer_network.sync import Synchronizer
from syncmesh.infrastructure.sqlite.repository import Repository
from syncmesh.shared.settings import Settings


def get_repository(request: Request) -> Repository:
    """Return the repository attached to the running application."""
    return request.app.state.repository


def get_synchronizer(request: Request) -> Synchronizer:
    """Return the synchronizer attached to the running application."""
    return request.app.state.synchronizer


def get_settings(request: Request) -> Settings:
    """Return the validated settings attached to the running application."""
    return request.app.state.settings


def get_inventory_service(request: Request) -> InventoryService:
    """Return the inventory use cases for the running node."""
    return InventoryService(request.app.state.repository)
