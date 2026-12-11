"""Client for the Sage Business Cloud Accounting (South Africa) API."""

from .client import SageClient, SageConfig
from .errors import SageAPIError, SageAuthError, SageConfigError

__all__ = ["SageClient", "SageConfig", "SageAPIError", "SageAuthError", "SageConfigError"]
__version__ = "0.1.0"
