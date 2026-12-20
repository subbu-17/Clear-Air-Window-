"""Database repository factory."""

from clear_air.config import get_settings
from clear_air.db.base import Repository
from clear_air.db.dynamodb import DynamoDBRepository
from clear_air.db.local_store import LocalRepository


def get_repository() -> Repository:
    settings = get_settings()
    if settings.storage_backend.lower() == "dynamodb":
        return DynamoDBRepository(settings=settings)
    return LocalRepository()


__all__ = ["Repository", "LocalRepository", "DynamoDBRepository", "get_repository"]
