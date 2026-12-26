"""Exercise SDAT pickup without a live exchange account or network."""
import io
import os
import socket
import ssl
import stat
from datetime import UTC, datetime
from types import SimpleNamespace
from unittest.mock import MagicMock, Mock, patch

import pytest

from metering.reception import transport
from testing.outbound import dns_answer, sent_bytes


@pytest.fixture
def gateway(tmp_path):
    tmp_path.chmod(0o700)
    return {"kind": "gateway", "protocol": "sftp", "directory": str(tmp_path)}


def test_sealed_gateway_receipt_and_repoll(tmp_path, gateway, monkeypatch):
    monkeypatch.setattr(transport, "_MAX_FILES", 1)
    pending = tmp_path / ".private.xml"
    pending.write_bytes(b"xml")
    pending.chmod(0o600)
    os.utime(pending, (1700000000, 1700000000))
    (tmp_path / "link.xml").symlink_to(pending)
    (tmp_path / "unsafe.xml").write_bytes(b"unsafe")
    (tmp_path / "unsafe.xml").chmod(0o644)
    os.mkfifo(tmp_path / "pipe.xml")
    receipts = {}

    def receive(source, **kwargs):
        assert source.seekable()
        assert source.read() == b"xml"
        assert kwargs["received_at"] == datetime.fromtimestamp(1700000000, UTC)
        assert len(kwargs["transport_id"]) == 64
        receipts[kwargs["transport_id"]] = source

    assert transport.poll(gateway, receive) == 0
    pending.rename(tmp_path / "first.xml")
    assert transport.poll(gateway, receive) == 1
    second = tmp_path / "second.xml"
    second.write_bytes(b"xml")
    second.chmod(0o600)
    os.utime(second, (1700000000, 1700000000))
    assert transport.poll(gateway, receive, seen=receipts.__contains__) == 1
    assert transport.poll(gateway, receive, seen=receipts.__contains__) == 0
    assert len(receipts) == 2 and all(source.closed for source in receipts.values())
    assert second.exists()


@pytest.mark.parametrize("name", ["future.xml", ".unpublished.tmp"])
def test_gateway_future_timestamp_does_not_block_valid_receipts(tmp_path, gateway, name):
    future = tmp_path / name
    future.write_bytes(b"future")
    future.chmod(0o600)
    tomorrow = datetime.now(UTC).timestamp() + 86400
    os.utime(future, (tomorrow, tomorrow))
    valid = tmp_path / "ready.xml"
    valid.write_bytes(b"ready")
    valid.chmod(0o600)
    captured = []

    def receive(source, **kwargs):
        captured.append(source.read())

    if name == "future.xml":
        with pytest.raises(transport.TransportError):
            transport.poll(gateway, receive)
    else:
        assert transport.poll(gateway, receive) == 1
    assert captured == [b"ready"]


def test_gateway_refuses_directory_links_public_access_and_wrong_owner(tmp_path, gateway):
    link = tmp_path / "redirect"
    link.symlink_to(tmp_path)
    for options in [{"directory": str(link)}, {"owner_uid": os.geteuid() + 1}, {"protocol": "ftp"}]:
        with pytest.raises(transport.TransportError):
            transport.poll(gateway | options, Mock())
    tmp_path.chmod(0o755)
    with pytest.raises(transport.TransportError):
        transport.poll(gateway, Mock())


@pytest.mark.parametrize("size,payload", [(2, b"abc"), (4, b"abc"), (3, b"\x1f\x8bX")])
def test_actual_length_and_disguised_gzip_rejected(size, payload, monkeypatch):
    monkeypatch.setattr(transport, "GZIP_LIMIT", 2)
    receive = Mock()
    with pytest.raises(transport.TransportError):
        transport._collect(
            {"kind": "sftp"}, [transport._Object("file.xml", size, "1")],
            lambda obj, write: [write(payload[:1]), write(payload[1:])], receive, lambda key: False, {},
        )
    receive.assert_not_called()


def test_explicit_ftp_tls_and_pinned_passive_data(tmp_path):
    password = tmp_path / "password"
    password.write_text("private\n")
    config = dict(kind="ftpes", host="hub.example", username="pickup", password_file=password)
    raw = MagicMock(spec=socket.socket)
    raw.family = socket.AF_INET
    raw.makefile.return_value = io.StringIO("220 welcome\r\n234 ready\r\n")
    control = MagicMock(spec=ssl.SSLSocket)
    control.getpeername.return_value = ("8.8.8.8", 21)
    control.makefile.return_value = io.StringIO(
        "331 login\r\n230 ok\r\n200 PBSZ\r\n200 PROT\r\n"
        "200 TYPE\r\n227 (127,0,0,1,156,64)\r\n150 list\r\n226 done\r\n"
        "200 TYPE\r\n227 (127,0,0,1,156,65)\r\n150 data\r\n226 done\r\n"
        "213 3\r\n213 20261223000000\r\n"
    )
    listing = MagicMock(spec=ssl.SSLSocket)
    listing.__enter__.return_value = listing
    listing.makefile.return_value = io.StringIO("type=file;size=3;modify=20261223000000; test.xml\r\n")
    data = MagicMock(spec=ssl.SSLSocket)
    data.__enter__.return_value = data
    data.recv.side_effect = [b"xml", b""]
    captured = []
    with (
        patch("urllib.request.getproxies", return_value={}),
        patch("socket.getaddrinfo", return_value=dns_answer("8.8.8.8", port=21)) as dns,
        patch("socket.socket", return_value=raw),
        patch("socket.create_connection") as passive,
        patch("ssl.SSLContext.wrap_socket", autospec=True, side_effect=[control, listing, data]) as tls,
    ):
        assert transport.poll(config, lambda source, **kw: captured.append(source.read())) == 1
    assert captured == [b"xml"]
    assert dns.call_count == 1
    raw.connect.assert_called_once_with(("8.8.8.8", 21))
    assert sent_bytes(raw) == b"AUTH TLS\r\n"
    assert sent_bytes(control).splitlines() == [
        b"USER pickup", b"PASS private", b"PBSZ 0", b"PROT P", b"TYPE A", b"PASV", b"MLSD",
        b"TYPE I", b"PASV", b"RETR test.xml", b"SIZE test.xml", b"MDTM test.xml",
    ]
    assert [call.args[0] for call in passive.call_args_list] == [("8.8.8.8", 40000), ("8.8.8.8", 40001)]
    for call in tls.call_args_list:
        assert call.kwargs["server_hostname"] == "hub.example"
        assert call.args[0].check_hostname and call.args[0].verify_mode == ssl.CERT_REQUIRED


def test_private_dns_answer_refuses_entire_destination(tmp_path):
    password = tmp_path / "password"
    password.write_text("private")
    config = dict(kind="ftpes", host="hub.example", username="pickup", password_file=password)
    with (
        patch("urllib.request.getproxies", return_value={}),
        patch("socket.getaddrinfo", return_value=dns_answer("8.8.8.8", "127.0.0.1", port=21)),
        patch("socket.socket") as sock,
        pytest.raises(transport.TransportError),
    ):
        transport.poll(config, Mock())
    sock.assert_not_called()


@pytest.fixture
def sftp():
    config = dict(kind="sftp", host="pickup.example", port=2222, username="pickup",
                  key_file="private-key", known_hosts="pins")
    module = MagicMock()
    ssh = module.Transport.return_value.__enter__.return_value
    client = ssh.open_sftp_client.return_value.__enter__.return_value
    attrs = SimpleNamespace(filename="private.xml", st_size=3, st_mtime=100, st_mode=stat.S_IFREG | 0o600)
    client.listdir_iter.side_effect = lambda *a, **kw: iter([attrs])
    client.lstat.return_value = attrs
    source = client.open.return_value.__enter__.return_value
    source.stat.return_value = attrs
    source.read.side_effect = [b"xml", b""]
    with patch.dict("sys.modules", paramiko=module), patch.object(transport, "_connect"):
        yield config, module, client, source, attrs


@pytest.mark.parametrize("trusted", [True, False])
def test_sftp_checks_host_before_authentication_and_skips_seen(sftp, trusted):
    config, module, client, _, attrs = sftp
    ssh = module.Transport.return_value.__enter__.return_value
    check = module.HostKeys.return_value.check
    check.return_value = trusted
    received = []
    if trusted:
        assert transport.poll(config, lambda stream, **kw: received.append(kw["transport_id"])) == 1
        attrs.st_mode = stat.S_IFREG | 0o400
        assert transport.poll(config, Mock(), seen=received.__contains__) == 0
        client.open.assert_called_once_with("./private.xml", "rb")
    else:
        with pytest.raises(transport.TransportError):
            transport.poll(config, Mock())
        ssh.auth_publickey.assert_not_called()
        module.PKey.from_path.assert_not_called()
    check.assert_called_with("[pickup.example]:2222", ssh.get_remote_server_key.return_value)


@pytest.mark.parametrize("changed_at", ["path_before", "handle_before", "handle_after", "path_after"])
def test_sftp_permission_change_prevents_handoff(sftp, changed_at):
    config, _, client, source, attrs = sftp
    changed = SimpleNamespace(**(vars(attrs) | {"st_mode": stat.S_IFREG | 0o666}))
    client.lstat.side_effect = [changed if changed_at == stage else attrs for stage in ("path_before", "path_after")]
    source.stat.side_effect = [changed if changed_at == stage else attrs for stage in ("handle_before", "handle_after")]
    receive = Mock()
    with pytest.raises(transport.TransportError):
        transport.poll(config, receive)
    receive.assert_not_called()


def test_remote_failure_does_not_disclose_details(caplog):
    with patch.object(transport, "_sftp", side_effect=OSError("private.xml")):
        with pytest.raises(transport.TransportError) as exc:
            transport.poll({"kind": "sftp"}, Mock())
    assert "private.xml" not in str(exc.value) + caplog.text
    assert exc.value.__context__ is None
    assert (exc.value.reason, exc.value.cause) == ("OSError", OSError)


def test_incomplete_listing_facts_refuse_only_that_file():
    ftp = transport._Datahub()
    lines = ["type=file;modify=1; no-size.xml", "type=file;size=x;modify=1; bad.xml", "type=file;size=3; no-time.xml",
             "nonsense", "type=dir;modify=1; sub", "type=file;size=3;modify=1; good.xml", "type=file;perm=r; notes.txt"]
    config = dict(kind="ftpes", host="hub.example", username="pickup", password_file=os.devnull)
    received = []
    with (
        patch.object(transport.Path, "read_text", return_value="secret"), patch.object(transport, "_connect"),
        patch.multiple(ftp, getresp=Mock(), login=Mock(), prot_p=Mock(), sendcmd=Mock(return_value="213 1"),
                       size=Mock(return_value=3), retrlines=lambda command, line: [line(entry) for entry in lines],
                       retrbinary=lambda command, write, **kw: write(b"xml")),
        pytest.raises(transport.TransportError, match="file_refused"),
    ):
        ftp.pickup(config, lambda source, **kw: received.append(source.read()), lambda key: False, {})
    assert received == [b"xml"]


def test_failed_file_moves_behind_the_others():
    failures, seen = {}, []

    def download(obj, write):
        seen.append(obj.name)
        if obj.name in {"a.xml", "b.xml"}:
            raise OSError
        write(b"xml")

    objects = [transport._Object(name, 3, "1") for name in ("a.xml", "b.xml", "c.xml")]
    for now in range(1, 5):
        with patch("time.time", return_value=now), pytest.raises(OSError):
            transport._collect({"kind": "sftp"}, objects, download, Mock(), lambda key: False, failures)
    assert seen == ["a.xml", "b.xml", "c.xml", "a.xml", "c.xml", "b.xml"]
    assert len(failures) == 2


def test_gateway_changed_during_copy_fails_without_handoff(tmp_path, gateway):
    source = tmp_path / "incoming.xml"
    source.write_bytes(b"xml")
    source.chmod(0o600)
    receive = Mock()

    def change_during_read(stream, write):
        write(stream.read())
        source.write_bytes(b"changed")

    with patch.object(transport, "_copy", change_during_read), pytest.raises(transport.TransportError):
        transport.poll(gateway, receive)
    receive.assert_not_called()


def test_listing_limit_and_no_partial_batch_on_overflow(tmp_path, gateway, monkeypatch):
    monkeypatch.setattr(transport, "_MAX_LISTING", 1)
    for name in ("first.xml", "second.xml"):
        item = tmp_path / name
        item.write_bytes(b"xml")
        item.chmod(0o600)
    receive = Mock()
    with pytest.raises(transport.TransportError):
        transport.poll(gateway, receive)
    receive.assert_not_called()
