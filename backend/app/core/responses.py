"""
Standard API response envelopes.
"""
from typing import Any, Generic, TypeVar

from pydantic import BaseModel

T = TypeVar("T")


class ErrorDetail(BaseModel):
    code: str
    retryable: bool = False


class APIResponse(BaseModel, Generic[T]):
    success: bool
    message: str
    data: T | None = None
    error: ErrorDetail | None = None

    @classmethod
    def ok(cls, data: Any = None, message: str = "Success") -> "APIResponse":
        return cls(success=True, message=message, data=data)

    @classmethod
    def fail(cls, code: str, message: str, retryable: bool = False) -> "APIResponse":
        return cls(
            success=False,
            message=message,
            data=None,
            error=ErrorDetail(code=code, retryable=retryable),
        )
