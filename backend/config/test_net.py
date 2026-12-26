import socket
import ssl
import urllib.error
import urllib.request
from datetime import UTC, datetime, timedelta
from unittest.mock import Mock, call, patch

import pytest
from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec

from config.net import ProxyRequiredError, PublicHostError, build_pinned_opener, resolve_destination
from testing.outbound import dns_answer, mock_http, sent_bytes


@pytest.mark.parametrize("ip", [
    "127.0.0.1", "10.0.0.1", "169.254.169.254", "0.0.0.0", "192.0.2.1",
    "100.64.0.1", "100.127.255.254", "224.0.0.1", "240.0.0.1",
    "::1", "::", "fc00::1", "fe80::1", "2001:db8::1", "ff02::1", "::ffff:127.0.0.1",
])
def test_non_public_addresses_are_refused_even_in_a_mixed_dns_answer(ip):
    with patch("config.net.socket.getaddrinfo", return_value=dns_answer("93.184.216.34", ip)):
        with pytest.raises(PublicHostError, match="public address"):
            resolve_destination("https://operator.example/data")


@pytest.mark.parametrize(("failure", "elapsed"), [
    (OSError("IPv6 unavailable"), 1),
    (TimeoutError("IPv6 timed out"), 10),
])
def test_checked_ipv4_fallback_gets_the_remaining_budget(failure, elapsed):
    first, second = Mock(), Mock()
    first.connect.side_effect = failure
    answer = dns_answer("2606:4700:4700::1111", "93.184.216.34", port=9443)
    with (
        patch("config.net.monotonic", side_effect=[100, 100, 100 + elapsed]),
        patch("config.net.socket.getaddrinfo", side_effect=[answer]) as resolve,
        patch("config.net.socket.socket", side_effect=[first, second]) as make_socket,
    ):
        destination = resolve_destination("https://operator.example:9443/data")
        assert destination.connect(("operator.example", 9443), 20, None) is second
    resolve.assert_called_once_with("operator.example", 9443, type=socket.SOCK_STREAM)
    assert make_socket.call_args_list == [
        call(socket.AF_INET6, socket.SOCK_STREAM, socket.IPPROTO_TCP),
        call(socket.AF_INET, socket.SOCK_STREAM, socket.IPPROTO_TCP),
    ]
    first.connect.assert_called_once_with(("2606:4700:4700::1111", 9443, 0, 0))
    first.settimeout.assert_called_once_with(10)
    first.close.assert_called_once()
    second.connect.assert_called_once_with(("93.184.216.34", 9443))
    assert second.settimeout.call_args_list == [call(20 - elapsed), call(20)]
    second.close.assert_not_called()


def test_no_new_socket_after_the_connection_budget_expires():
    with (
        patch("config.net.monotonic", side_effect=[0, 0, 10]),
        patch("socket.getaddrinfo", return_value=dns_answer("93.184.216.34", "93.184.216.35")),
        patch("socket.socket") as make_socket,
    ):
        make_socket.return_value.connect.side_effect = TimeoutError
        destination = resolve_destination("https://operator.example")
        with pytest.raises(TimeoutError):
            destination.connect(("operator.example", 443), 10)
        make_socket.assert_called_once()
        make_socket.return_value.close.assert_called_once()


def test_opener_requires_a_checked_destination_and_explicit_timeout():
    request = urllib.request.Request("https://operator.example/")
    opener = build_pinned_opener(urllib.request.HTTPRedirectHandler)
    with mock_http(dns=[dns_answer("93.184.216.34")]) as (resolve, _, _):
        with pytest.raises(urllib.error.URLError, match="Missing checked"):
            opener.open(request, timeout=10)
        resolve.assert_not_called()
        request.destination = resolve_destination(request.full_url)
        with pytest.raises(urllib.error.URLError, match="positive timeout"):
            opener.open(request)


def test_ipv6_literal_proxy_exception_uses_the_bracketed_authority():
    host = "2606:4700:4700::1111"
    url = f"https://[{host}]:9443/"
    opener = build_pinned_opener(urllib.request.HTTPRedirectHandler)
    proxies = {"https": "http://proxy.example", "no": f"[{host}]:9443"}
    with mock_http(b"HTTP/1.1 200 OK\r\n\r\n", dns=[dns_answer(host, port=9443)], proxies=proxies) as (_, sockets, tls):
        request = urllib.request.Request(url)
        request.destination = resolve_destination(url)
        with opener.open(request, timeout=10) as response:
            assert response.status == 200
        sockets[0].connect.assert_called_once_with((host, 9443, 0, 0))
        assert f"Host: [{host}]:9443\r\n".encode() in sent_bytes(sockets[0])
        assert tls.call_args.kwargs["server_hostname"] == host
        proxies["no"] = f"[{host}]:443"
        with pytest.raises(ProxyRequiredError):
            opener.open(request, timeout=10)


def test_pinned_https_verifies_the_certificate_for_the_url_host(tmp_path):
    """Run the opener's real TLS context against a synthetic peer using only memory BIOs."""
    key = ec.generate_private_key(ec.SECP256R1())
    name = x509.Name([x509.NameAttribute(x509.NameOID.COMMON_NAME, "operator.example")])
    now = datetime.now(UTC)
    cert = (
        x509.CertificateBuilder()
        .subject_name(name).issuer_name(name).public_key(key.public_key())
        .serial_number(1).not_valid_before(now - timedelta(days=1)).not_valid_after(now + timedelta(days=1))
        .add_extension(x509.SubjectAlternativeName([x509.DNSName("operator.example")]), critical=False)
        .sign(key, hashes.SHA256())
    )
    pem = cert.public_bytes(serialization.Encoding.PEM)
    identity = tmp_path / "test.pem"
    identity.write_bytes(pem + key.private_bytes(
        serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8, serialization.NoEncryption(),
    ))
    peer = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    peer.load_cert_chain(identity)

    def handshake(context, sock, *, server_hostname):
        context.load_verify_locations(cadata=pem.decode("ascii"))
        incoming, outgoing = ssl.MemoryBIO(), ssl.MemoryBIO()
        client = context.wrap_bio(incoming, outgoing, server_hostname=server_hostname)
        server = peer.wrap_bio(outgoing, incoming, server_side=True)
        for _ in range(8):
            complete = True
            for side in (client, server):
                try:
                    side.do_handshake()
                except ssl.SSLWantReadError:
                    complete = False
            if complete:
                return sock
        pytest.fail("TLS handshake did not finish")

    def fetch(host):
        request = urllib.request.Request(f"https://{host}/")
        request.destination = resolve_destination(request.full_url)
        return opener.open(request, timeout=10)

    opener = build_pinned_opener(urllib.request.HTTPRedirectHandler)
    with mock_http(b"HTTP/1.1 200 OK\r\n\r\n", b"", dns=[dns_answer("93.184.216.34")] * 2) as (_, sockets, tls):
        tls.side_effect = handshake
        with fetch("operator.example") as response:
            assert response.status == 200
        with pytest.raises(urllib.error.URLError) as error:
            fetch("other.example")
        assert isinstance(error.value.reason, ssl.SSLCertVerificationError)
        sockets[1].sendall.assert_not_called()


def test_exhausting_the_checked_addresses_fails_without_resolving_again():
    with (
        patch("config.net.socket.getaddrinfo", side_effect=[dns_answer("93.184.216.34")]) as resolve,
        patch("config.net.socket.socket") as make_socket,
    ):
        sock = make_socket.return_value
        sock.connect.side_effect = TimeoutError("timed out")
        destination = resolve_destination("https://operator.example/data")
        with pytest.raises(TimeoutError):
            destination.connect(("operator.example", 443), 10, None)
        resolve.assert_called_once()
        make_socket.assert_called_once()
        sock.close.assert_called_once()


@pytest.mark.parametrize("address", [("another.example", 443), ("operator.example", 80)])
def test_a_different_authority_cannot_reuse_the_checked_addresses(address):
    with (
        patch("config.net.socket.getaddrinfo", return_value=dns_answer("93.184.216.34")),
        patch("config.net.socket.socket") as make_socket,
    ):
        destination = resolve_destination("https://operator.example/data")
        with pytest.raises(OSError):
            destination.connect(address, 10, None)
        make_socket.assert_not_called()


@pytest.mark.parametrize("url", ["https://operator.example:bogus/data", "https://operator.example:65536/data", "https://[broken/data"])
def test_malformed_urls_fail_before_resolution(url):
    with patch("config.net.socket.getaddrinfo") as resolver:
        with pytest.raises(PublicHostError, match="invalid"):
            resolve_destination(url)
        resolver.assert_not_called()


def test_no_resolved_addresses_is_not_public():
    with patch("config.net.socket.getaddrinfo", return_value=[]):
        with pytest.raises(PublicHostError, match="resolved"):
            resolve_destination("https://operator.example/data")


def test_overlong_dns_label_is_an_invalid_url_not_a_unicode_error():
    with pytest.raises(PublicHostError, match="invalid host") as caught:
        resolve_destination("https://" + "x" * 64 + ".example/data")
    assert caught.value.reason == "invalid_url"
