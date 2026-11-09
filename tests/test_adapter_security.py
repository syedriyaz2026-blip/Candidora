import pytest

from backend.adapters import GreenhouseAdapter, SourceUnavailable


@pytest.mark.parametrize(
    "url",
    [
        "http://boards-api.greenhouse.io/v1/boards/example/jobs",
        "https://127.0.0.1/internal",
        "https://attacker.example/jobs",
        "https://user:password@boards-api.greenhouse.io/jobs",
    ],
)
def test_provider_fetch_rejects_unapproved_destinations(url):
    with pytest.raises(SourceUnavailable, match="approved HTTPS provider"):
        GreenhouseAdapter({"board": "example"}).fetch(url)
