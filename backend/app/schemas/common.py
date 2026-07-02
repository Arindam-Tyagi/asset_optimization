"""Common Pydantic response schemas shared across all API modules."""
from __future__ import annotations

from typing import Generic, TypeVar

from pydantic import BaseModel, ConfigDict

T = TypeVar("T")


class SuccessResponse(BaseModel, Generic[T]):
    """Standard success response envelope."""

    model_config = ConfigDict(extra="forbid")

    success: bool = True
    data: T


class ErrorDetail(BaseModel):
    """Machine-readable error detail."""

    model_config = ConfigDict(extra="forbid")

    code: str
    message: str
    field: str | None = None
    meta: dict | None = None


class ErrorResponse(BaseModel):
    """Standard error response envelope."""

    model_config = ConfigDict(extra="forbid")

    success: bool = False
    error: ErrorDetail


class PaginationMeta(BaseModel):
    """Pagination metadata included with paginated responses."""

    model_config = ConfigDict(extra="forbid")

    page: int
    page_size: int
    total: int
    total_pages: int

    @classmethod
    def create(cls, page: int, page_size: int, total: int) -> "PaginationMeta":
        total_pages = max(1, -(-total // page_size))  # ceiling division
        return cls(page=page, page_size=page_size, total=total, total_pages=total_pages)


class PaginatedResponse(BaseModel, Generic[T]):
    """Standard paginated response envelope."""

    model_config = ConfigDict(extra="forbid")

    success: bool = True
    data: list[T]
    meta: PaginationMeta
