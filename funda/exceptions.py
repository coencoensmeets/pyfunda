"""Exception types raised by pyfunda."""


class FundaError(Exception):
    """Base exception for pyfunda errors."""


class FingerprintError(FundaError):
    """Raised when no configured TLS fingerprint can reach Funda."""


class FundaRequestError(FundaError, RuntimeError):
    """Raised when Funda rejects or fails an HTTP request."""


class ListingNotFound(FundaError, LookupError):
    """Raised when a listing cannot be found."""


class SearchError(FundaError, RuntimeError):
    """Raised when the Funda search endpoint rejects a query.

    ``status_code`` holds the HTTP status when the failure came from an HTTP
    response, and is ``None`` for parse errors or connection failures.
    """

    def __init__(self, message: str, *, status_code: int | None = None) -> None:
        super().__init__(message)
        self.status_code = status_code


class PriceHistoryError(FundaError, LookupError):
    """Raised when price history cannot be fetched for a listing."""
