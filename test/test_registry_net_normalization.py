"""Registry host normalization: encoded spellings must not bypass the lexical check (CWE-918)."""

import pytest

from darkos.control.registry_net import RegistryClientError, url_origin, validate_registry_endpoint


@pytest.mark.parametrize(
    "url",
    [
        "http://169.254.169%2e254",
        "http://%31%36%39.254.169.254",
        "http://１６９.２５４.１６９.２５４",
        "http://169。254。169。254",
        "http://METADATA.google%2einternal",
    ],
)
def test_encoded_metadata_hosts_blocked(url: str) -> None:
    with pytest.raises(RegistryClientError, match="Prohibited"):
        validate_registry_endpoint(url)


@pytest.mark.parametrize("url", ["http://1.2.3.4\x00", "http://bad%00host", "http://a%20b.example"])
def test_control_characters_rejected_cleanly(url: str) -> None:
    with pytest.raises(RegistryClientError, match="Invalid host"):
        validate_registry_endpoint(url)


def test_idn_host_accepted() -> None:
    assert validate_registry_endpoint("https://münchen.example/") == "https://münchen.example"


def test_origin_compares_normalized_hosts() -> None:
    assert url_origin("http://Reg%2eexample:80/v2/") == url_origin("http://reg.example/v2/")
