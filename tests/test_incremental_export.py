import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

from bin.content_package_manager import ContentPackageManager


class IncrementalExportTest(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.pack = {'meta': {'slug': 'books', 'name': 'Reading list', 'code': 'test-pack'},
                     'cards': [{'filename': 'a.card'}, {'filename': 'b.card'}]}
        self.wm = Mock(workspace_path=temp.name)
        self.wm._get_absolute_path.side_effect = lambda path: str(self.root / path)
        self.wm.font_manager.lang = 'zh'
        self.output = self.root / 'ContentPackage/Reading list_arkhambuild.json'
        self.images = self.root / 'avif_cards/books'
        self.write('a', '001')
        self.write('b', '002')
        renderer = patch('bin.incremental_export.render_images', side_effect=self.render)
        self.renderer = renderer.start()
        self.addCleanup(renderer.stop)
        validator = patch.object(ContentPackageManager, '_validate_image_urls')
        validator.start()
        self.addCleanup(validator.stop)

    def write(self, name, number, **fields):
        data = dict(type='事件卡', name=name, body='Original', build_code=f':books:{number}')
        data.update(fields)
        (self.root / (name + '.card')).write_text(json.dumps(data), encoding='utf-8')

    @staticmethod
    def render(workspace, card, names, target, quality):
        for filename in names:
            (target / filename).write_text(card['body'], encoding='utf-8')

    def export(self, images=True, ok=True):
        result = ContentPackageManager(self.pack, self.wm).export_to_arkhambuild(export_avif=images)
        self.assertEqual(result['success'], ok, result.get('error'))
        return result

    def test_repeat_and_edit(self):
        first = self.export()
        self.assertEqual(first['avif']['rendered'], 2)
        before = self.output.stat().st_mtime_ns
        self.renderer.reset_mock()
        with patch('bin.content_package_manager.Card2ArkhamDBConverter') as converter:
            self.assertFalse(self.export()['json_stats']['written'])
            converter.assert_not_called()
        self.renderer.assert_not_called()
        self.assertEqual(before, self.output.stat().st_mtime_ns)
        self.write('a', '001', body='Changed')
        result = self.export()
        self.assertEqual(result['json_stats']['converted'], 1)
        self.assertEqual(result['avif']['rendered'], 1)
        rows = result['arkhamdb_data']['data']['cards']
        self.assertEqual(rows[1], first['arkhamdb_data']['data']['cards'][1])
        self.assertEqual(rows[0]['text'], 'Changed')

    def test_json_only_and_missing_images(self):
        self.export()
        self.write('b', '002', body='Changed')
        self.assertTrue(self.export(images=False)['json_stats']['written'])
        self.assertEqual((self.images / '002.avif').read_text(), 'Original')
        result = self.export()
        self.assertEqual(result['avif']['rendered'], 1)
        self.assertFalse(result['json_stats']['written'])
        (self.images / '001_thumbnail.avif').unlink()
        self.assertEqual(self.export()['avif']['rendered'], 1)
        (self.images / '001.avif').write_text('truncated')
        self.assertEqual(self.export()['avif']['rendered'], 1)

    def test_reference_renumber_and_removal(self):
        self.write('b', '002', duplicate_of='a.card')
        self.export()
        self.write('a', '003')
        r = self.export()
        self.assertEqual(r['avif']['rendered'], 1)
        self.assertEqual(r['arkhamdb_data']['data']['cards'][1]['duplicate_of'], ':books:003')
        self.assertFalse((self.images / '001.avif').exists())
        self.pack['cards'].pop()
        (self.images / '002.avif').write_text('user file')
        r = self.export()
        self.assertEqual(r['json_stats']['removed'], 1)
        self.assertEqual(len(r['arkhamdb_data']['data']['cards']), 1)
        self.assertEqual((self.images / '002.avif').read_text(), 'user file')
        self.assertFalse((self.images / '002_thumbnail.avif').exists())

    def test_bound_text_changes_base_without_rendering_base(self):
        self.write('a', '001', id='0123456789abcdef')
        config = {'custom': {'bind': {'path': 'a.card'}}}
        self.write('b', '002', type='定制卡', tts_config=config, body='Original')
        self.export()
        self.write('b', '002', type='定制卡', tts_config=config, body='Edited')
        result = self.export()
        self.assertEqual(result['json_stats']['converted'], 1)
        rows = result['arkhamdb_data']['data']['cards']
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]['customization_text'], 'Edited')
        self.assertEqual(result['avif']['rendered'], 1)
        self.assertEqual((self.images / '002.avif').read_text(), 'Edited')

    def test_metadata_order_and_corrupt_index(self):
        self.export()
        self.pack['cards'].reverse()
        self.pack['meta']['author'] = 'New'
        r = self.export()
        self.assertEqual(r['json_stats']['converted'], 0)
        self.assertEqual(r['avif']['rendered'], 0)
        self.assertEqual(r['arkhamdb_data']['data']['cards'][0]['name'], 'b')
        self.assertEqual(r['arkhamdb_data']['meta']['author'], 'New')
        self.output.with_name('.' + self.output.name + '.index').write_text('{')
        self.assertEqual(self.export()['json_stats']['converted'], 2)

    def test_failure_does_not_mark_images_complete(self):
        self.export()
        self.write('b', '002', body='Retry')
        self.renderer.side_effect = ValueError('render failed')
        self.export(ok=False)
        self.assertEqual((self.images / '002.avif').read_text(), 'Original')
        self.renderer.side_effect = self.render
        self.assertEqual(self.export()['avif']['rendered'], 1)
        self.assertEqual((self.images / '002.avif').read_text(), 'Retry')

    def test_duplicate_or_missing_input_preserves_output(self):
        self.export()
        before = self.output.read_bytes()
        self.write('b', '001')
        self.export(ok=False)
        (self.root / 'b.card').unlink()
        self.export(ok=False)
        self.assertEqual(self.output.read_bytes(), before)

    def test_independent_back_and_default_back(self):
        self.write('a', '001', version='2.0', back={'type': '故事卡', 'name': 'Story'})
        r = self.export()
        self.assertTrue((self.images / '001b.avif').is_file())
        self.assertIn(':books:001b', [row['code'] for row in r['arkhamdb_data']['data']['cards']])
        self.assertEqual(self.export()['json_stats']['converted'], 0)
        self.write('a', '001', version='2.0', back={'type': '玩家卡背'})
        r = self.export()
        self.assertFalse((self.images / '001b.avif').exists())
        self.assertEqual(len(r['arkhamdb_data']['data']['cards']), 2)
