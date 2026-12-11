class SageError(Exception):
    """Base class for all errors raised by this package."""


class SageConfigError(SageError):
    """Missing or invalid configuration (credentials, company id, ...)."""


class SageAPIError(SageError):
    """The API answered with an error status."""

    def __init__(self, status_code: int, message: str, url: str = ""):
        self.status_code = status_code
        self.message = message
        self.url = url
        super().__init__(f"HTTP {status_code}: {message}")


class SageAuthError(SageAPIError):
    """Credentials or API key were rejected (HTTP 401/403)."""
