"""
Common exceptions and HTTP error helpers.
"""
from fastapi import HTTPException, status


class AppError(Exception):
    """Base application error."""
    def __init__(self, code: str, message: str, retryable: bool = False):
        self.code = code
        self.message = message
        self.retryable = retryable
        super().__init__(message)


class NotFoundError(AppError):
    def __init__(self, entity: str):
        super().__init__("NOT_FOUND", f"{entity} not found")


class PermissionError(AppError):
    def __init__(self, msg: str = "Insufficient permissions"):
        super().__init__("PERMISSION_DENIED", msg)


class ConflictError(AppError):
    def __init__(self, msg: str):
        super().__init__("CONFLICT", msg)


class SlotConflictError(AppError):
    def __init__(self):
        super().__init__(
            "SLOT_CONFLICT",
            "The selected slot is no longer available",
            retryable=True,
        )


# HTTP shortcuts
def http_not_found(entity: str = "Resource") -> HTTPException:
    return HTTPException(status_code=404, detail=f"{entity} not found")


def http_forbidden() -> HTTPException:
    return HTTPException(status_code=403, detail="Insufficient permissions")


def http_unauthorized() -> HTTPException:
    return HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Could not validate credentials",
        headers={"WWW-Authenticate": "Bearer"},
    )
