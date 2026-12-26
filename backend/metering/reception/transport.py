"""Private, read-only SDAT pickup. Only operator settings may select sources."""
import ftplib
import hashlib
import json
import logging
import os
import posixpath
import re
import ssl
import stat
import tempfile
import time
import urllib.request
from contextlib import closing, contextmanager
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path

from config.net import resolve_destination

from .envelope import GZIP_LIMIT, XML_LIMIT
from .intake import Refused

_TIMEOUT = 30
_CHUNK = 128 * 1024
_MAX_LISTING = 10_000
_MAX_FILES = 10
_FILENAME = re.compile(r"[^./\\\x00-\x1f\x7f][^/\\\x00-\x1f\x7f]*\.xml(?:\.gz)?", re.I)


class TransportError(Exception):
    """A fixed reason or an exception class name. No protocol replies, object names or credentials."""

    def __init__(self, reason="refused", cause=None):
        super().__init__(reason)
        self.reason = reason[:32]
        self.cause = cause or type(self)


@dataclass(frozen=True, repr=False)
class _Object:
    name: str
    size: int
    version: str
    received_at: datetime | None = None
    local_identity: tuple | None = None
    mode: int | None = None


def _digest(*parts):
    return hashlib.sha256(json.dumps(parts, separators=(",", ":")).encode()).hexdigest()


def _copy(source, write):
    while block := source.read(_CHUNK):
        write(block)


def _collect(config, objects, download, receive, seen, failures):
    captured = 0
    refused = False
    candidates = [
        (_digest(config["kind"], obj.name, obj.size, obj.version), obj) for obj in objects
        if len(obj.name) <= 256 and _FILENAME.fullmatch(obj.name) and obj.name == obj.name.strip()
    ]
    # A failure ends the poll. Try such files last, oldest failure first, so one cannot hold up the rest.
    candidates.sort(key=lambda candidate: failures.get(candidate[0], 0))
    for identity, obj in candidates:
        if seen(identity):
            continue
        limit = GZIP_LIMIT if config["kind"] == "ftpes" or obj.name.lower().endswith(".gz") else XML_LIMIT
        # A bad gateway clock must not prevent capture of unrelated files.
        if not 0 < obj.size <= limit or (obj.received_at is not None and obj.received_at > datetime.now(UTC)):
            refused = True
            continue
        failures[identity] = time.time()
        with tempfile.TemporaryFile() as target:
            prefix = bytearray()

            def write(block):
                prefix.extend(block[:2 - len(prefix)])
                end = target.tell() + len(block)
                if end > obj.size or (prefix == b"\x1f\x8b" and end > GZIP_LIMIT):
                    raise TransportError("size_changed")
                target.write(block)

            download(obj, write)
            if target.tell() != obj.size:
                raise TransportError("size_changed")
            target.seek(0)
            receive(target, transport_id=identity, received_at=obj.received_at or datetime.now(UTC))
        del failures[identity]
        captured += 1
        if captured == _MAX_FILES:
            break
    if refused:
        raise TransportError("file_refused")
    return captured


def _bounded(entries):
    for index, entry in enumerate(entries):
        if index >= _MAX_LISTING:
            raise TransportError("listing_limit")
        yield entry


def _connect(config, port):
    host = config["host"]
    if not re.fullmatch(r"[a-zA-Z0-9.-]+", host) or not config["username"].strip():
        raise TransportError("settings")
    proxies = urllib.request.getproxies()
    scheme = "ftp" if config["kind"] == "ftpes" else "sftp"
    if (proxies.get(scheme) or proxies.get("all")) and not urllib.request.proxy_bypass_environment(host):
        raise TransportError("proxy")
    destination = resolve_destination(f"{scheme}://{host}:{port}", allowed_schemes={scheme})
    return destination.connect((host, port), _TIMEOUT)


class _Datahub(ftplib.FTP_TLS):
    def getmultiline(self):
        # ftplib caps individual lines but concatenates multiline replies without a bound.
        self._remaining_lines = 64
        return super().getmultiline()

    def getline(self):
        if not self._remaining_lines:
            raise TransportError("reply_limit")
        self._remaining_lines -= 1
        return super().getline()

    def makepasv(self):
        # Even an authenticated PASV reply must never redirect the data socket.
        _, port = super().makepasv()
        if not 40000 <= port <= 40249:
            raise TransportError("passive_port")
        return self.sock.getpeername()[0], port

    def pickup(self, config, *callbacks):
        password = Path(config["password_file"]).read_text().rstrip("\r\n")
        if not password:
            raise TransportError("settings")
        # Initialize the control channel as FTP.connect does, using the pinned socket.
        self.host = config["host"]
        self.sock = _connect(config, 21)
        self.af = self.sock.family
        self.file = self.sock.makefile("r", encoding=self.encoding)
        self.welcome = self.getresp()
        self.login(config["username"], password, secure=True)
        self.prot_p()
        self.set_pasv(True)
        objects = []
        count = 0

        def listed(line):
            nonlocal count
            count += 1
            if count > _MAX_LISTING:
                raise TransportError("listing_limit")
            metadata, _, name = line.partition(" ")
            facts = dict(item.partition("=")[::2] for item in metadata.lower().split(";"))
            if facts.get("type") == "file":
                size, version = facts.get("size", ""), facts.get("modify", "")
                # Refuse only this file if the server omits what a safe pickup needs.
                complete = re.fullmatch("[0-9]{1,12}", size) and version
                objects.append(_Object(name, int(size) if complete else 0, version))

        # FTP.mlsd buffers an unbounded response before yielding its first entry.
        self.retrlines("MLSD", listed)

        def download(obj, write):
            self.retrbinary(f"RETR {obj.name}", write, blocksize=_CHUNK)
            if self.size(obj.name) != obj.size or self.sendcmd(f"MDTM {obj.name}") != f"213 {obj.version}":
                raise TransportError("file_changed")

        return _collect(config, objects, download, *callbacks)


def _sftp(config, *callbacks):
    import paramiko

    host = config["host"]
    port = config.get("port", 22)
    label = host if port == 22 else f"[{host}]:{port}"
    keys = paramiko.HostKeys(config["known_hosts"])
    directory = config.get("directory", ".")
    # Paramiko can log server banners, paths and exception details on its own thread.
    logger = logging.getLogger("sdat.private_ssh")
    logger.propagate = False
    if not logger.handlers:
        logger.addHandler(logging.NullHandler())
    with closing(_connect(config, port)) as sock, paramiko.Transport(sock) as ssh:
        ssh.set_log_channel(logger.name)
        ssh.banner_timeout = ssh.auth_timeout = ssh.channel_timeout = _TIMEOUT
        ssh.start_client(timeout=_TIMEOUT)
        if not keys.check(label, ssh.get_remote_server_key()):
            raise TransportError("host_key")
        ssh.auth_publickey(config["username"], paramiko.PKey.from_path(config["key_file"]))
        if not ssh.is_authenticated():
            raise TransportError("login")
        with ssh.open_sftp_client() as client:
            client.get_channel().settimeout(_TIMEOUT)
            objects = [
                _Object(item.filename, item.st_size, str(item.st_mtime), mode=item.st_mode)
                for item in _bounded(client.listdir_iter(directory, read_aheads=1))
                if stat.S_ISREG(item.st_mode) and item.st_mtime is not None
            ]

            def download(obj, write):
                path = posixpath.join(directory, obj.name)

                def verify(attrs):
                    if (attrs.st_mode != obj.mode or attrs.st_size != obj.size
                            or str(attrs.st_mtime) != obj.version):
                        raise TransportError("file_changed")

                verify(client.lstat(path))
                with client.open(path, "rb") as source:
                    verify(source.stat())
                    _copy(source, write)
                    verify(source.stat())
                verify(client.lstat(path))

            return _collect(config, objects, download, *callbacks)


@contextmanager
def _directory(path):
    if not path.is_absolute() or ".." in path.parts or path == Path("/"):
        raise TransportError("settings")
    flags = os.O_DIRECTORY | os.O_NOFOLLOW | os.O_RDONLY
    fd = os.open("/", flags)
    try:
        for part in path.parts[1:]:
            child = os.open(part, flags, dir_fd=fd)
            os.close(fd)
            fd = child
        yield fd
    finally:
        os.close(fd)


def _gateway(config, *callbacks):
    if config["protocol"] not in {"ftpes", "sftp"}:
        raise TransportError("settings")
    owner = config.get("owner_uid", os.geteuid())

    def private(attrs):
        return attrs.st_uid == owner and not attrs.st_mode & 0o077

    def describe(name, attrs):
        if stat.S_ISREG(attrs.st_mode) and private(attrs) and attrs.st_nlink == 1:
            timestamp = datetime.fromtimestamp(attrs.st_mtime, UTC)
            # Device numbers can differ across workers mounting the same volume.
            local_identity = attrs.st_dev, attrs.st_ino, attrs.st_ctime_ns
            return _Object(name, attrs.st_size, str(attrs.st_mtime_ns), timestamp, local_identity)

    with _directory(Path(config["directory"])) as fd:
        if not private(os.fstat(fd)):
            raise TransportError("directory_access")

        def download(obj, write):
            flags = os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK
            with os.fdopen(os.open(obj.name, flags, dir_fd=fd), "rb") as source:
                if describe(obj.name, os.fstat(source.fileno())) != obj:
                    raise TransportError("file_changed")
                _copy(source, write)
                if describe(obj.name, os.fstat(source.fileno())) != obj:
                    raise TransportError("file_changed")

        with os.scandir(fd) as entries:
            objects = []
            for entry in _bounded(entries):
                obj = describe(entry.name, entry.stat(follow_symlinks=False))
                if obj:
                    objects.append(obj)
        return _collect(config, objects, download, *callbacks)


def poll(config, receive, *, seen=lambda transport_id: False, failures=None):
    """Invoke receive synchronously for each complete unseen object on this endpoint.

    ``failures`` maps the transport IDs that failed to when. Keep it between polls.
    """
    callbacks = receive, seen, {} if failures is None else failures
    try:
        if config.get("kind") == "ftpes":
            with closing(_Datahub(context=ssl.create_default_context(), timeout=_TIMEOUT)) as ftp:
                return ftp.pickup(config, *callbacks)
        if config.get("kind") == "sftp":
            return _sftp(config, *callbacks)
        if config.get("kind") == "gateway":
            return _gateway(config, *callbacks)
        raise TransportError("settings")
    except TransportError as exc:
        reason, cause = exc.reason, exc.cause
    except Refused as exc:
        reason, cause = exc.code, Refused
    except Exception as exc:
        cause = type(exc)
        reason = cause.__name__
    raise TransportError(reason, cause)
