"""Stable gateway errors shared across edge policies."""

from collections.abc import Mapping


class GatewayError(Exception):
    """An expected request failure rendered with the portfolio error contract."""

    def __init__(
        self,
        *,
        status_code: int,
        error: str,
        error_type: str,
        headers: Mapping[str, str] | None = None,
    ) -> None:
        super().__init__(error)
        self.status_code = status_code
        self.error = error
        self.error_type = error_type
        self.headers = dict(headers or {})
