"""Structured API error exceptions for machine-readable error codes."""


class ApiError(Exception):
    """HTTP error carrying status_code, localized detail message, and machine-readable code."""

    def __init__(self, status_code: int, message: str, code: str) -> None:
        super().__init__(message)
        self.status_code = status_code
        self.message = message
        self.code = code
