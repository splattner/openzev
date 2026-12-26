"""Exercise urllib and http.client with synthetic DNS, sockets and TLS."""
import io
import socket
from contextlib import contextmanager
from unittest.mock import Mock, patch


def dns_answer(*ips, port=443):
    return [
        (socket.AF_INET6 if ":" in ip else socket.AF_INET, socket.SOCK_STREAM, socket.IPPROTO_TCP, "",
         (ip, port, 0, 0) if ":" in ip else (ip, port))
        for ip in ips
    ]


@contextmanager
def mock_http(*responses, dns, proxies=None):
    """One DNS answer per lookup and one wire response per socket, no real I/O."""
    sockets = []
    for response in responses:
        sock = Mock(spec=socket.socket)
        sock.makefile.return_value = io.BytesIO(response)
        sockets.append(sock)
    with (
        patch("urllib.request.getproxies", return_value=proxies or {}),
        patch("socket.getaddrinfo", side_effect=dns) as resolve,
        patch("socket.socket", side_effect=sockets),
        patch("ssl.SSLContext.wrap_socket", autospec=True, side_effect=lambda ctx, sock, **kw: sock) as tls,
    ):
        yield resolve, sockets, tls


def sent_bytes(sock):
    return b"".join(call.args[0] for call in sock.sendall.call_args_list)
