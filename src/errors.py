"""Typed API errors. Author: Aryanmouli Cherupalli"""


class ApiError(Exception):
    status_code = 500
    code = "internal_error"

    def __init__(self, message, details=None):
        super().__init__(message)
        self.message = message
        self.details = details or {}


class ValidationError(ApiError):
    status_code = 400
    code = "validation_error"


class UnauthorizedError(ApiError):
    status_code = 401
    code = "unauthorized"


class NotFoundError(ApiError):
    status_code = 404
    code = "not_found"


class MethodNotAllowedError(ApiError):
    status_code = 405
    code = "method_not_allowed"


class ConflictError(ApiError):
    status_code = 409
    code = "conflict"
