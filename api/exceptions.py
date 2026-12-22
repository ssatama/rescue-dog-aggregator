# api/exceptions.py

"""
Standardized exception handling for the API.

This module provides consistent error handling patterns across all endpoints.
"""

import logging
from typing import Any

import psycopg2
from fastapi import HTTPException, status
from pydantic import ValidationError as PydanticValidationError

logger = logging.getLogger(__name__)


class APIException(HTTPException):
    """Base exception class for API errors."""

    def __init__(
        self,
        status_code: int,
        detail: str,
        error_code: str | None = None,
        headers: dict[str, Any] | None = None,
    ):
        super().__init__(status_code=status_code, detail=detail, headers=headers)
        self.error_code = error_code


class DatabaseError(APIException):
    """Database-related errors."""

    def __init__(self, detail: str, original_error: Exception | None = None):
        super().__init__(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Database error: {detail}",
            error_code="DATABASE_ERROR",
        )
        self.original_error = original_error


class ValidationError(APIException):
    """Validation-related errors."""

    def __init__(self, detail: str, field: str | None = None):
        super().__init__(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=f"Validation error: {detail}",
            error_code="VALIDATION_ERROR",
        )
        self.field = field


class NotFoundError(APIException):
    """Resource not found errors."""

    def __init__(self, resource: str, identifier: Any):
        super().__init__(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"{resource} not found: {identifier}",
            error_code="NOT_FOUND",
        )


class InvalidInputError(APIException):
    """Invalid input errors."""

    def __init__(self, detail: str, field: str | None = None):
        super().__init__(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=detail,
            error_code="INVALID_INPUT",
        )
        self.field = field


def handle_database_error(error: Exception, operation: str) -> None:
    """
    Handle database errors with Sentry capture, logging, and exception raising.

    This function captures the error to Sentry with operation context
    before logging and raising a DatabaseError.

    Args:
        error: The database error that occurred
        operation: Description of the operation that failed
    """
    # Import Sentry here to avoid circular imports with monitoring module
    import sentry_sdk

    # Capture to Sentry with context
    error_type = "database" if isinstance(error, psycopg2.Error) else type(error).__name__.lower()
    with sentry_sdk.new_scope() as scope:
        scope.set_tag("error.type", error_type)
        scope.set_tag("operation", operation)
        scope.set_context(
            "database",
            {
                "operation": operation,
                "error_type": type(error).__name__,
                "error_message": str(error),
            },
        )
        sentry_sdk.capture_exception(error, scope=scope)

    if isinstance(error, psycopg2.Error):
        logger.error(f"Database error during {operation}: {error}")
        raise DatabaseError(f"Failed to {operation}", original_error=error)
    else:
        logger.exception(f"Unexpected error during {operation}: {error}")
        raise DatabaseError(f"Unexpected error during {operation}", original_error=error)


def handle_validation_error(error: Exception, context: str) -> None:
    """
    Handle validation errors with proper logging and exception raising.

    Args:
        error: The validation error that occurred
        context: Description of the validation context
    """
    import sentry_sdk

    # Capture to Sentry with context
    with sentry_sdk.new_scope() as scope:
        scope.set_tag("error.type", "validation")
        scope.set_tag("context", context)
        scope.set_context(
            "validation",
            {
                "context": context,
                "error_type": type(error).__name__,
                "error_message": str(error),
            },
        )
        sentry_sdk.capture_exception(error, scope=scope)

    if isinstance(error, PydanticValidationError):
        logger.error(f"Validation error in {context}: {error}")
        raise ValidationError(str(error))
    else:
        logger.exception(f"Unexpected validation error in {context}: {error}")
        raise ValidationError(f"Validation failed in {context}")


# Standard error responses
STANDARD_RESPONSES = {
    400: {"description": "Bad Request - Invalid parameters"},
    401: {"description": "Unauthorized - Authentication required"},
    404: {"description": "Not Found - Resource does not exist"},
    422: {"description": "Unprocessable Entity - Validation error"},
    429: {"description": "Too Many Requests - Rate limit exceeded"},
    500: {"description": "Internal Server Error - Database or system error"},
    503: {"description": "Service Unavailable - External service error"},
}


# Enhanced Animals Exceptions
class EnhancedAnimalError(Exception):
    """Base exception for enhanced animal operations."""

    def __init__(
        self,
        message: str,
        animal_id: int | None = None,
        operation: str | None = None,
        details: dict[str, Any] | None = None,
    ):
        self.message = message
        self.animal_id = animal_id
        self.operation = operation
        self.details = details or {}
        super().__init__(self.message)

    def to_dict(self) -> dict[str, Any]:
        """Convert exception to dictionary for API responses."""
        return {
            "error": self.__class__.__name__,
            "message": self.message,
            "animal_id": self.animal_id,
            "operation": self.operation,
            "details": self.details,
        }


class DatabaseRetryExhaustedError(EnhancedAnimalError):
    """Raised when all database retry attempts fail."""

    pass


class DataNormalizationError(EnhancedAnimalError):
    """Raised when LLM data cannot be normalized."""

    pass
