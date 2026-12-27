"""Standalone reader for operator uploads. Only the exit status leaves this process."""

from io import BytesIO
import re
import resource
import sys

from pypdf import PdfReader, apply_configuration
from pypdf.generic import ArrayObject, DictionaryObject, FloatObject, IndirectObject, NumberObject, StreamObject

MAX_PAGES = 500
MAX_OBJECTS = 50_000
MAX_VALUES = 250_000
REJECTED = 3

# Inspect parsed names, including those in object streams. Page text and image
# bytes are not PDF dictionaries and must not be searched for these strings.
UNSUPPORTED_KEYS = {
    "/AA", "/JS", "/JavaScript", "/AcroForm", "/XFA", "/EmbeddedFiles", "/EF",
    "/AF", "/Collection", "/RichMediaContent", "/RichMediaSettings", "/3DD",
}
UNSUPPORTED_ANNOTATIONS = {
    "/FileAttachment", "/Widget", "/RichMedia", "/Screen", "/Movie", "/Sound", "/3D",
}
ACTIVE_ACTIONS = {
    "/GoToR", "/GoToE", "/GoToDp", "/Launch", "/Thread", "/Sound", "/Movie",
    "/Hide", "/Named", "/SubmitForm", "/ResetForm", "/ImportData", "/JavaScript",
    "/SetOCGState", "/Rendition", "/Trans", "/GoTo3DView",
}


def _passive(dictionary):
    # DictionaryObject[key] resolves indirect values, unlike dict.get().
    if not UNSUPPORTED_KEYS.isdisjoint(dictionary):
        return False
    kind = dictionary["/Type"] if "/Type" in dictionary else None
    if kind in ("/Filespec", "/EmbeddedFile"):
        return False
    if "/Subtype" in dictionary and dictionary["/Subtype"] in UNSUPPORTED_ANNOTATIONS:
        return False
    if isinstance(dictionary, StreamObject) and ("/F" in dictionary or "/Ref" in dictionary):
        return False  # external streams and reference XObjects
    if "/OpenAction" in dictionary:
        # Office exports commonly set an initial page or zoom.
        initial = dictionary["/OpenAction"]
        if not isinstance(initial, ArrayObject) and initial["/S"] != "/GoTo":
            return False
    if "/A" in dictionary:
        action = dictionary["/A"]
        # Tagged documents also use /A for layout attributes.
        if isinstance(action, DictionaryObject) and "/S" in action and action["/S"] not in ("/GoTo", "/URI"):
            return False
    subtype = dictionary["/S"] if "/S" in dictionary else None
    if subtype in ACTIVE_ACTIONS or (kind == "/Action" and subtype not in ("/GoTo", "/URI")):
        return False
    if subtype in ("/GoTo", "/URI") and "/Next" in dictionary:
        return False
    if subtype == "/URI":
        uri = dictionary["/URI"]
        return isinstance(uri, str) and uri.lower().startswith(("https://", "http://", "mailto:"))
    return True


def _check_graph(trailer):
    pending = [trailer]
    seen = set()
    for _ in range(MAX_VALUES):
        if not pending:
            return True
        value = pending.pop()
        if isinstance(value, IndirectObject):
            reference = (value.idnum, value.generation)
            if reference in seen:
                continue
            seen.add(reference)
            value = value.get_object()
            if value is None or isinstance(value, IndirectObject) or len(seen) > MAX_OBJECTS:
                return False
        if isinstance(value, DictionaryObject):
            if not _passive(value):
                return False
            pending.extend(value.values())
        elif isinstance(value, ArrayObject):
            pending.extend(value)
    return False


def _valid_pdf(body):
    if not re.match(rb"%PDF-(?:1\.[0-7]|2\.0)[ \t]*[\r\n]", body) or not body.rstrip().endswith(b"%%EOF"):
        return False
    reader = PdfReader(
        BytesIO(body), strict=True, root_object_recovery_limit=0,
        xref_stream_maximum_entries=MAX_OBJECTS, xref_rebuild_maximum_entries=MAX_OBJECTS,
    )
    if reader.is_encrypted or not 0 < reader.trailer["/Size"] <= MAX_OBJECTS:
        return False
    catalog = reader.trailer["/Root"]
    tree = catalog["/Pages"]
    if catalog["/Type"] != "/Catalog" or tree["/Type"] != "/Pages":
        return False
    if "/Version" in catalog and not re.fullmatch(r"/(?:1\.[0-7]|2\.0)", catalog["/Version"]):
        return False
    if not 0 < tree["/Count"] <= MAX_PAGES or len(reader.pages) != tree["/Count"]:
        return False
    for page in reader.pages:
        box = page["/MediaBox"]
        if page["/Type"] != "/Page" or not isinstance(box, ArrayObject) or len(box) != 4:
            return False
        if not all(isinstance(item.get_object(), (NumberObject, FloatObject)) for item in box):
            return False
        if "/Contents" in page:
            contents = page["/Contents"]
            streams = contents if isinstance(contents, ArrayObject) else [contents]
            if any(not isinstance(item.get_object(), StreamObject) for item in streams):
                return False
    return _check_graph(reader.trailer)


if __name__ == "__main__":
    # Never change the web worker's limits. Setup failures are distinct from
    # rejected input. No document, parser diagnostics or core dump is retained.
    resource.setrlimit(resource.RLIMIT_CORE, (0, 0))
    resource.setrlimit(resource.RLIMIT_AS, (256 * 1024**2, 256 * 1024**2))
    resource.setrlimit(resource.RLIMIT_CPU, (3, 3))
    with apply_configuration(
        page_tree_maximum_entries=2_000, page_tree_maximum_page_entries=MAX_VALUES,
        stream_decoding_work_maximum_length=32 * 1024**2, jbig2dec_binary=None,
    ):
        try:
            accepted = _valid_pdf(sys.stdin.buffer.read())
        except Exception:
            # A malformed object can fail lazily, including during traversal.
            accepted = False
    sys.exit(0 if accepted else REJECTED)
