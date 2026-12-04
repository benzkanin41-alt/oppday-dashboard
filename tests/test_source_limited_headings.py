"""Exact source-limited heading exceptions must not expand source admission."""
import hashlib
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from scripts import markdown_import as importer


class SourceLimitedHeadingTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        root = Path(self.temp.name)
        self.summary = root / 'summary'
        self.event = '2026-12-03'
        (self.summary / self.event).mkdir(parents=True)
        (root / self.event / 'LHK').mkdir(parents=True)
        self.name = 'LHK Earning call 3Q69 (Source-limited).md'
        self.summary_file = self.summary / self.event / self.name
        self.primary_file = root / self.event / 'LHK' / self.name
        self.data = '# LHK Earning call 3Q69 (Source-limited)\n\nExample\n'.encode()
        self.summary_file.write_bytes(self.data)
        self.primary_file.write_bytes(self.data)
        self.digest = hashlib.sha256(self.data).hexdigest()
        self.key = ('LHK', '3Q69', self.name)
        self.alias = {'ticker': 'LHK', 'eventDate': self.event,
                      'filename': self.name, 'sha256': self.digest}
        root_patch = patch.object(importer, 'summary_root', return_value=self.summary)
        map_patch = patch.dict(importer.SOURCE_LIMITED_HEADINGS, {self.key: self.digest})
        root_patch.start()
        map_patch.start()
        self.addCleanup(root_patch.stop)
        self.addCleanup(map_patch.stop)

    def test_only_hash_bound_explicit_alias_is_discovered(self):
        with self.assertRaisesRegex(ValueError, 'No Earning call Markdown'):
            importer.discover('3Q69', [])
        importer.verify_alias_sources('3Q69', self.alias)
        self.assertEqual(importer.discover('3Q69', [self.alias]), [self.summary_file])

    def test_future_admission_requires_hash_bound_accepted_evidence(self):
        root = Path(self.temp.name)
        release = root / 'accepted-release'
        previous = root / 'previous-import'
        release.mkdir()
        previous.mkdir()
        auth_path = previous / 'authorization.json'
        request_path = previous / 'import.json'
        auth_path.write_text('{}', encoding='utf-8')
        request_path.write_text(json.dumps({
            'quarter': '3Q69', 'additionEventDate': self.event,
            'sourceAliases': [self.alias],
            'entries': [{'originalPath': str(self.summary_file), 'disposition': 'add'}],
        }), encoding='utf-8')
        (release / 'manifest.json').write_text(json.dumps({
            'markdownImportId': 'accepted', 'markdownImportVerification': {
                'requestSha256': importer.store.sha256(request_path),
                'authorizationSha256': importer.store.sha256(auth_path),
            },
        }), encoding='utf-8')
        current = root / 'current.json'
        current.write_text('{}', encoding='utf-8')
        with patch.object(importer.store, 'CURRENT', current), \
             patch.object(importer.store, 'current_pointer', return_value={'releaseId': 'accepted'}), \
             patch.object(importer.store, 'release_directory', return_value=release), \
             patch.object(importer, 'import_directory', return_value=previous):
            aliases = importer.source_aliases('3Q69')
            self.assertEqual(aliases, [self.alias])
            self.assertEqual(importer.discover('3Q69', aliases), [self.summary_file])
            request_path.write_text('{}', encoding='utf-8')
            with self.assertRaisesRegex(ValueError, 'evidence changed'):
                importer.source_aliases('3Q69')

    def test_changed_pair_and_heading_bytes_are_rejected(self):
        self.primary_file.write_bytes(self.data + b'changed')
        with self.assertRaisesRegex(ValueError, 'hash changed or copies differ'):
            importer.verify_alias_sources('3Q69', self.alias)
        self.summary_file.write_bytes(self.data + b'changed')
        with self.assertRaisesRegex(ValueError, 'heading differs'):
            importer.read_markdown(self.summary_file, 'LHK', '3Q69')

    def test_wrong_name_ticker_and_quarter_are_rejected(self):
        renamed = self.summary_file.with_name('LHK Earning call 3Q69 other.md')
        renamed.write_bytes(self.data)
        for path, ticker, quarter in ((renamed, 'LHK', '3Q69'),
                                      (self.summary_file, 'VL', '3Q69'),
                                      (self.summary_file, 'LHK', '2Q69')):
            with self.subTest(path=path, ticker=ticker, quarter=quarter):
                with self.assertRaisesRegex(ValueError, 'heading differs'):
                    importer.read_markdown(path, ticker, quarter)

    def test_only_two_exact_heading_exceptions_exist(self):
        self.assertEqual(set(importer.SOURCE_LIMITED_HEADINGS), {
            ('LHK', '3Q69', 'LHK Earning call 3Q69 (Source-limited).md'),
            ('VL', '3Q69', 'VL Earning call 3Q69 (Source-limited).md'),
        })


if __name__ == '__main__':
    unittest.main()
