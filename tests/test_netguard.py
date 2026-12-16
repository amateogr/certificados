import pytest

from certfolio.netguard import FetchError, UnsafeURL, is_public_ip, safe_fetch, validate_url

ALLOW = ["coursera.org", "credly.com"]


def public(_host):
    return ["93.184.216.34"]


@pytest.mark.parametrize(
    "ip",
    ["127.0.0.1", "10.0.0.1", "172.16.5.4", "192.168.1.1", "169.254.169.254", "100.64.0.1",
     "0.0.0.0", "::1", "fe80::1", "fc00::1", "::ffff:127.0.0.1", "224.0.0.1", "not-an-ip"],
)
def test_non_public_ips_rejected(ip):
    assert not is_public_ip(ip)


@pytest.mark.parametrize("ip", ["8.8.8.8", "93.184.216.34", "2606:4700:4700::1111"])
def test_public_ips_accepted(ip):
    assert is_public_ip(ip)


def test_valid_url_and_subdomain_accepted():
    v = validate_url("https://www.coursera.org/verify/ABC?x=1", ALLOW, resolver=public)
    assert v.host == "www.coursera.org"
    assert v.path == "/verify/ABC?x=1"
    assert v.ip == "93.184.216.34"


@pytest.mark.parametrize(
    "url",
    [
        "http://www.coursera.org/x",
        "ftp://coursera.org/x",
        "https://user:pw@coursera.org/x",
        "https://coursera.org:8443/x",
        "https://evilcoursera.org/x",
        "https://coursera.org.evil.com/x",
        "https://evil.com/?u=coursera.org",
        "https://127.0.0.1/x",
        "https://[::1]/x",
        "https://localhost/x",
        "https:///x",
        "javascript:alert(1)",
        "https://coursera.org/" + "a" * 3000,
        "",
    ],
)
def test_bad_urls_rejected(url):
    with pytest.raises(UnsafeURL):
        validate_url(url, ALLOW, resolver=public)


def test_dns_rebinding_to_private_ip_rejected():
    with pytest.raises(UnsafeURL):
        validate_url("https://coursera.org/x", ALLOW, resolver=lambda h: ["10.0.0.5"])


def test_any_private_answer_among_many_rejected():
    with pytest.raises(UnsafeURL):
        validate_url("https://coursera.org/x", ALLOW, resolver=lambda h: ["93.184.216.34", "169.254.169.254"])


def test_unresolvable_host_rejected():
    with pytest.raises(UnsafeURL):
        validate_url("https://coursera.org/x", ALLOW, resolver=lambda h: [])


def fake_transport(responses):
    calls = []

    def transport(v, max_bytes):
        calls.append(v.url)
        return responses[len(calls) - 1]

    transport.calls = calls
    return transport


def fetch(transport, **kw):
    return safe_fetch(
        "https://coursera.org/a", ALLOW, resolver=public, transport=transport,
        max_bytes=1000, allowed_types=("text/html", "application/pdf"), **kw,
    )


def test_fetch_returns_body_and_type():
    t = fake_transport([(200, {"content-type": "text/html; charset=utf-8"}, b"<p>hi</p>")])
    res = fetch(t)
    assert res.body == b"<p>hi</p>"
    assert res.content_type == "text/html"
    assert res.url == "https://coursera.org/a"


def test_redirect_to_allowed_host_is_followed_and_revalidated():
    t = fake_transport([
        (302, {"location": "/b"}, b""),
        (200, {"content-type": "application/pdf"}, b"%PDF-"),
    ])
    res = fetch(t)
    assert t.calls == ["https://coursera.org/a", "https://coursera.org/b"]
    assert res.url == "https://coursera.org/b"


def test_redirect_to_disallowed_host_is_blocked():
    t = fake_transport([(302, {"location": "https://evil.com/x"}, b"")])
    with pytest.raises(UnsafeURL):
        fetch(t)


def test_redirect_to_metadata_ip_is_blocked():
    t = fake_transport([(302, {"location": "https://169.254.169.254/latest"}, b"")])
    with pytest.raises(UnsafeURL):
        fetch(t)


def test_too_many_redirects():
    t = fake_transport([(302, {"location": "/a"}, b"")] * 10)
    with pytest.raises(FetchError):
        fetch(t)


def test_non_200_is_error():
    with pytest.raises(FetchError):
        fetch(fake_transport([(404, {}, b"")]))


def test_disallowed_content_type_is_error():
    with pytest.raises(FetchError):
        fetch(fake_transport([(200, {"content-type": "application/octet-stream"}, b"x")]))
