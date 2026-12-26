"""Offline E66 validation with one isolated bundle per edition."""

import logging
from pathlib import Path
from threading import Lock
from urllib.parse import unquote

from lxml import etree

logger = logging.getLogger(__name__)

_BUNDLE = Path(__file__).resolve().with_name("sdat_xsd")
_ECH_LOCATIONS = (
    "http://www.ech.ch/xmlns/eCH-0046/5/eCH-0046-5-0.xsd",
    "http://www.ech.ch/xmlns/eCH-0010/7/eCH-0010-7-0.xsd",
    "http://www.ech.ch/xmlns/eCH-0044/4/eCH-0044-4-1.xsd",
)


class _BundleResolver(etree.Resolver):
    def __init__(self, directory):
        # Python and libxml2 escape different characters in local file URIs.
        self.files = {unquote(path.as_uri()): path for path in directory.glob("*.xsd")}
        if directory == _BUNDLE / "2p0":
            for url in _ECH_LOCATIONS:
                self.files[url] = directory / url.rsplit("/", 1)[1]

    def resolve(self, url, public_id, context):
        path = self.files.get(unquote(url) if url.startswith("file:") else url)
        if path is None or path.is_symlink():
            raise OSError(f"Schema outside selected SDAT bundle: {url}")
        data = path.read_bytes()
        if path == _BUNDLE / "ValidatedMeteredData_CoreComponents_1p6.xsd":
            # libxml2 rejects the inline type on a prohibited attribute.
            # Normalize only the legacy compiler input, never the vendor file.
            doc = etree.fromstring(data, etree.XMLParser(resolve_entities=False, no_network=True))
            for attr in doc.iter("{http://www.w3.org/2001/XMLSchema}attribute"):
                if attr.get("use") == "prohibited":
                    for child in list(attr):
                        attr.remove(child)
            data = etree.tostring(doc)
        return self.resolve_string(data, context, base_url=url)


class _E66Schema:
    def __init__(self, entry):
        self.entry = entry
        self._lock = Lock()
        self._schema = None

    def assert_valid(self, root):
        # The validator owns a mutable error log. Keep diagnostics local to
        # this delivery as well as compiling each bundle just once.
        with self._lock:
            self._compile()
            self._schema.assertValid(root)

    def preload(self):
        with self._lock:
            self._compile()

    def _compile(self):
        if self._schema is None:
            parser = etree.XMLParser(resolve_entities=False, load_dtd=False, no_network=True)
            parser.resolvers.add(_BundleResolver(self.entry.parent))
            self._schema = etree.XMLSchema(etree.parse(self.entry.as_uri(), parser))


E66_SCHEMAS = {
    "ValidatedMeteredData_16": _E66Schema(_BUNDLE / "ValidatedMeteredData_1p6.xsd"),
    "ValidatedMeteredData": _E66Schema(_BUNDLE / "2p0" / "ValidatedMeteredData_2p0.xsd"),
}


def preload_schemas(schemas):
    """Compile every edition, leaving a broken bundle to fail its own imports."""
    for root, schema in schemas.items():
        try:
            schema.preload()
        except Exception:
            logger.exception("SDAT schema %s could not be preloaded", root)


# lxml swaps a process-wide document loader while it compiles a schema and while
# it parses any XML, so another thread can cut a compilation off from its bundle.
# Compile on import, before the server starts any thread.
preload_schemas(E66_SCHEMAS)
