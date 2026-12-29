"""Error texts must not repeat request addresses, which can hold coordinates."""

import aiohttp
from yarl import URL

from custom_components.kalavahti.api import error_text

ADDRESS = URL(
    "https://api.open-meteo.com/v1/forecast?latitude=60.7390&longitude=24.7730"
)


def test_status_without_address() -> None:
    info = aiohttp.RequestInfo(ADDRESS, "GET", {}, ADDRESS)
    err = aiohttp.ClientResponseError(info, (), status=503)
    assert "60.7390" in str(err)
    assert error_text(err) == "HTTP 503"
    assert error_text(TimeoutError()) == "TimeoutError"
