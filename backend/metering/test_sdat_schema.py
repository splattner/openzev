"""Offline E66 validation, independently of import persistence."""

import shutil
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import mock

from lxml import etree

from metering.importers import sdat_schema
from metering.importers.sdat_schema import E66_SCHEMAS, _BundleResolver, _E66Schema
from testing.sdat import CONS_ID, build_e66, quarter_block


class OfflineSchemaTests(unittest.TestCase):
    def test_concurrent_first_use_compiles_once_per_edition(self):
        schemas = {root: _E66Schema(schema.entry) for root, schema in E66_SCHEMAS.items()}
        block = quarter_block(CONS_ID, "2025-06-02T22:00:00Z", 1)

        def validate(case):
            root, invalid = case
            document = etree.fromstring(build_e66([block], root=root))
            if invalid:
                document.find(f".//{{http://www.strom.ch}}{invalid}").text = "7"
            try:
                schemas[root].assert_valid(document)
            except etree.DocumentInvalid as exc:
                return exc.error_log.last_error.path
            return None

        cases = [(root, invalid) for invalid in ("Status", "HeaderVersion", None) for root in schemas] * 3
        with mock.patch.object(etree, "XMLSchema", wraps=etree.XMLSchema) as compile_schema:
            with ThreadPoolExecutor(max_workers=6) as pool:
                results = list(pool.map(validate, cases))
            self.assertEqual(compile_schema.call_count, 2)
        for (root, invalid), path in zip(cases, results, strict=True):
            with self.subTest(root=root, invalid=invalid):
                if invalid:
                    self.assertIn(invalid, path)
                else:
                    self.assertIsNone(path)

    def test_resolver_denies_sibling_bundles_and_unlisted_urls(self):
        old = E66_SCHEMAS["ValidatedMeteredData_16"].entry
        new = E66_SCHEMAS["ValidatedMeteredData"].entry
        for entry, other in ((old, new), (new, old)):
            resolver = _BundleResolver(entry.parent)
            for url in (
                other.as_uri(),
                "http://example.invalid/eCH-0046-5-0.xsd",
                "http://www.ech.ch/xmlns/eCH-0046/5/eCH-0046-5-%30.xsd",
                "file:///not-a-schema",
            ):
                with self.subTest(entry=entry.name, url=url), self.assertRaises(OSError):
                    resolver.resolve(url, None, None)

    def test_bundles_in_a_directory_with_uri_special_characters(self):
        block = quarter_block(CONS_ID, "2025-06-02T22:00:00Z", 1)
        original = sdat_schema._BUNDLE
        with TemporaryDirectory() as directory:
            bundle = shutil.copytree(original, Path(directory) / "SDAT (+@)")
            with mock.patch.object(sdat_schema, "_BUNDLE", bundle):
                for root, schema in E66_SCHEMAS.items():
                    with self.subTest(root=root):
                        fresh = _E66Schema(bundle / schema.entry.relative_to(original))
                        fresh.assert_valid(etree.fromstring(build_e66([block], root=root)))
