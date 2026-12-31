"""Standalone reader for operator uploads. Only the exit status leaves this process."""

from io import BytesIO
import re
import resource
import sys

from pypdf import PdfReader, apply_configuration
from pypdf.errors import LimitReachedError, PyPdfError
from pypdf.generic import (
    ArrayObject, DictionaryObject, FloatObject, IndirectObject, NameObject, NullObject, NumberObject, StreamObject,
)

MAX_PAGES = 500
MAX_OBJECTS = 50_000
MAX_VALUES = 250_000
REJECTED = 3
TOO_COMPLEX = 4
UNSUPPORTED = 5

# Inspect parsed dictionary names, including those in object streams.
UNSUPPORTED_KEYS = {
    "/AA", "/JS", "/JavaScript", "/XFA", "/EmbeddedFiles", "/EF",
    "/AF", "/Collection", "/RichMediaContent", "/RichMediaSettings", "/3DD",
}
UNSUPPORTED_ANNOTATIONS = {
    "/FileAttachment", "/Widget", "/RichMedia", "/Screen", "/Movie", "/Sound", "/3D",
}
RESOURCE_MAPS = {"/Font", "/XObject", "/ExtGState", "/ColorSpace", "/Pattern", "/Shading", "/Properties"}
ALLOWED_ACTIONS = ("/GoTo", "/URI")
ACTIVE_ACTIONS = {
    "/GoToR", "/GoToE", "/GoToDp", "/Launch", "/Thread", "/Sound", "/Movie",
    "/Hide", "/Named", "/SubmitForm", "/ResetForm", "/ImportData", "/JavaScript",
    "/SetOCGState", "/Rendition", "/Trans", "/GoTo3DView", "/RichMediaExecute",
}


class UnsupportedPdf(Exception):
    """Readable, but outside the static document policy."""


def _name(dictionary, key):
    # DictionaryObject[key] resolves indirect values, unlike dict.get().
    # A key such as /S may instead name a destination or a font glyph.
    value = dictionary[key] if key in dictionary else None
    return value if isinstance(value, NameObject) else None


def _explicit_destinations(dictionary):
    # /Dests keys are arbitrary names. Only make an exception for a map
    # of page destinations, and still walk every referenced object.
    if isinstance(dictionary, StreamObject):
        return False
    for key in dictionary:
        target = dictionary[key]
        if isinstance(target, DictionaryObject) and "/D" in target:
            target = target["/D"]
        if not isinstance(target, ArrayObject) or len(target) < 2:
            return False
        page = target[0].get_object()
        if not isinstance(page, DictionaryObject) or _name(page, "/Type") != "/Page":
            return False
        if not isinstance(target[1], NameObject) or target[1] not in (
            "/XYZ", "/Fit", "/FitH", "/FitV", "/FitR", "/FitB", "/FitBH", "/FitBV",
        ):
            return False
    return True


def _passive(dictionary):
    if not UNSUPPORTED_KEYS.isdisjoint(dictionary):
        return False
    kind = _name(dictionary, "/Type")
    if "/AcroForm" in dictionary:
        # Static exports can retain an empty field array. Still inspect the
        # entire dictionary below, including XFA, scripts and any widgets.
        form = dictionary["/AcroForm"]
        if kind != "/Catalog" or not isinstance(form, DictionaryObject) or isinstance(form, StreamObject):
            return False
        if "/Fields" not in form or not isinstance(form["/Fields"], ArrayObject) or form["/Fields"]:
            return False
    if kind in ("/Filespec", "/EmbeddedFile"):
        return False
    if _name(dictionary, "/Subtype") in UNSUPPORTED_ANNOTATIONS:
        return False
    if isinstance(dictionary, StreamObject) and ("/F" in dictionary or "/Ref" in dictionary):
        return False  # external streams and reference XObjects
    if "/OpenAction" in dictionary:
        # Office exports commonly set an initial page or zoom.
        initial = dictionary["/OpenAction"]
        if not isinstance(initial, ArrayObject) and (
            not isinstance(initial, DictionaryObject) or _name(initial, "/S") != "/GoTo"
        ):
            return False
    if "/A" in dictionary:
        action = dictionary["/A"]
        # Tagged documents also use /A for layout attributes.
        if isinstance(action, DictionaryObject) and "/S" in action and _name(action, "/S") not in ALLOWED_ACTIONS:
            return False
    subtype = _name(dictionary, "/S")
    if subtype in ACTIVE_ACTIONS or (kind == "/Action" and subtype not in ALLOWED_ACTIONS):
        return False
    if subtype in ALLOWED_ACTIONS and "/Next" in dictionary:
        return False
    if subtype == "/URI":
        uri = dictionary["/URI"]
        return isinstance(uri, str) and uri.lower().startswith(("https://", "http://", "mailto:"))
    return True


def _child_context(parent, context, key):
    # Keys inside these maps are author-chosen names. Their values still
    # need full inspection, including references also used outside the map.
    if context in ("names", "destinations"):
        return None
    if key == "/Resources":
        return "resources"
    if context == "resources" and key in RESOURCE_MAPS:
        return "names"
    if key == "/CharProcs" and _name(parent, "/Subtype") == "/Type3":
        return "names"
    if key == "/RoleMap" and _name(parent, "/Type") == "/StructTreeRoot":
        return "names"
    if key == "/Dests" and _name(parent, "/Type") == "/Catalog":
        return "destinations"
    return None


def _check_graph(trailer):
    pending = [(trailer, None)]
    seen = set()
    remaining = MAX_VALUES - 1
    while pending:
        value, context = pending.pop()
        if isinstance(value, IndirectObject):
            reference = (value.idnum, value.generation, context)
            if reference in seen:
                continue
            if len(seen) >= MAX_OBJECTS:
                raise LimitReachedError
            seen.add(reference)
            value = value.get_object()
            if value is None or isinstance(value, IndirectObject):
                return False
        if not isinstance(value, (DictionaryObject, ArrayObject)):
            continue
        # Budget every entry before queuing children, without storing scalars.
        remaining -= len(value)
        if remaining < 0:
            raise LimitReachedError
        if isinstance(value, DictionaryObject):
            if context == "destinations":
                if not _explicit_destinations(value):
                    return False
            elif context == "names":
                if isinstance(value, StreamObject):
                    return False
            elif not _passive(value):
                raise UnsupportedPdf
            children = value.items()
        else:
            children = enumerate(value)
        for key, child in children:
            if isinstance(child, (IndirectObject, DictionaryObject, ArrayObject)):
                pending.append((child, _child_context(value, context, key)))
    return True


def _valid_pdf(body):
    if not re.match(rb"%PDF-(?:1\.[0-7]|2\.0)[ \t]*[\r\n]", body) or not body.rstrip().endswith(b"%%EOF"):
        return False
    reader = PdfReader(
        BytesIO(body), strict=True, root_object_recovery_limit=0,
        xref_stream_maximum_entries=MAX_OBJECTS, xref_rebuild_maximum_entries=MAX_OBJECTS,
    )
    if reader.is_encrypted:
        raise UnsupportedPdf
    if reader.trailer["/Size"] <= 0:
        return False
    if reader.trailer["/Size"] > MAX_OBJECTS:
        raise LimitReachedError
    catalog = reader.trailer["/Root"]
    tree = catalog["/Pages"]
    if catalog["/Type"] != "/Catalog" or tree["/Type"] != "/Pages":
        return False
    if "/Version" in catalog and not re.fullmatch(r"/(?:1\.[0-7]|2\.0)", catalog["/Version"]):
        return False
    if tree["/Count"] > MAX_PAGES:
        raise LimitReachedError
    if tree["/Count"] <= 0 or len(reader.pages) != tree["/Count"]:
        return False
    for page in reader.pages:
        box = page["/MediaBox"]
        if page["/Type"] != "/Page" or not isinstance(box, ArrayObject) or len(box) != 4:
            return False
        if not all(isinstance(item.get_object(), (NumberObject, FloatObject)) for item in box):
            return False
        if "/Contents" in page:
            contents = page["/Contents"]
            if isinstance(contents, NullObject):
                continue
            streams = contents if isinstance(contents, ArrayObject) else [contents]
            if any(not isinstance(item.get_object(), StreamObject) for item in streams):
                return False
    return _check_graph(reader.trailer)


def _exit_code(body):
    try:
        return 0 if _valid_pdf(body) else REJECTED
    except UnsupportedPdf:
        return UNSUPPORTED
    except (PyPdfError, MemoryError, RecursionError, LookupError, TypeError, ValueError, ArithmeticError, EOFError) as exc:
        # pypdf can wrap resource limits in a generic read error.
        cause = exc
        for _ in range(16):
            if isinstance(cause, (LimitReachedError, MemoryError)):
                return TOO_COMPLEX
            cause = cause.__cause__ or cause.__context__
            if cause is None:
                break
        return REJECTED


if __name__ == "__main__":
    # Never change the web worker's limits. Setup failures are distinct from
    # rejected input. No document, parser diagnostics or core dump is retained.
    resource.setrlimit(resource.RLIMIT_CORE, (0, 0))
    resource.setrlimit(resource.RLIMIT_AS, (160 * 1024**2, 160 * 1024**2))
    resource.setrlimit(resource.RLIMIT_CPU, (3, 4))
    with apply_configuration(
        page_tree_maximum_entries=2_000, page_tree_maximum_page_entries=MAX_VALUES,
        stream_decoding_work_maximum_length=32 * 1024**2, jbig2dec_binary=None,
    ):
        sys.exit(_exit_code(sys.stdin.buffer.read()))
