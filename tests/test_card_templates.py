import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock

from bin.card_templates import TemplateStore, TemplateError
from bin.card2arkhamdb import Card2ArkhamDBConverter


class CardTemplatesTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.store = TemplateStore(tmp.name)
        self.card = {
            'name': '追猎者', 'type': '敌人卡', 'version': '2.0', 'art_version': '2.0',
            'signature_variant': '替换', 'signature_base': '原版.card', 'body': '<反应> 示例',
            'picture_base64': 'illustration', 'id': 'old', 'build_code': ':old:010',
            'tts_config': {'script_id': 'old', 'version': 'v2'},
            'back': {'type': '故事卡', 'version': '2.0', 'name': '尾声', 'body': '另一面', 'build_code': '010b'}
        }
        self.payload = dict(name='  夜巡  ', card=self.card)

    def test_reopen_workspace_and_strip_identifiers(self):
        item = self.store.save(self.payload)
        self.assertEqual(item['name'], '夜巡')
        self.assertNotIn('card', item)
        reopened = TemplateStore(self.root)
        self.assertEqual(reopened.catalog(), dict(items=[item], errors=[]))
        card = reopened.read(item['id'])['card']
        self.assertNotIn('id', card)
        self.assertNotIn('build_code', card)
        self.assertNotIn('build_code', card['back'])
        self.assertEqual(card['tts_config'], {'version': 'v2'})
        self.assertEqual(card['back']['body'], '另一面')
        self.assertEqual(card['picture_base64'], 'illustration')
        self.assertEqual(card['signature_base'], '原版.card')
        self.assertEqual(self.card['tts_config']['script_id'], 'old')
        self.assertFalse(list(self.root.rglob('*.card')))
        self.assertEqual(TemplateStore(self.root / 'other').catalog()['items'], [])

    def test_edit_copy_conflict_and_delete(self):
        item = self.store.save(self.payload)
        key = item['id']
        copy = self.store.save(dict(self.payload, name='副本'))
        with self.assertRaises(TemplateError):
            self.store.save(self.payload)
        updated = dict(self.payload, card=dict(self.card, body='修订'), revision=item['revision'])
        new = self.store.save(updated, key)
        with self.assertRaises(TemplateError):
            self.store.save(updated, key)
        with self.assertRaises(TemplateError):
            self.store.delete(key, item['revision'])
        self.assertEqual(self.store.read(key)['card']['body'], '修订')
        self.store.delete(key, new['revision'])
        self.assertEqual(self.store.catalog()['items'], [copy])
        self.assertEqual(self.store.read(copy['id'])['card']['body'], self.card['body'])

    def test_bad_inputs_and_damaged_file(self):
        for payload in [dict(name=' ', card=self.card), dict(name='a', card={}),
                        dict(name='b', card=dict(self.card, back={}))]:
            with self.assertRaises(TemplateError):
                self.store.save(payload)
        with self.assertRaises(TemplateError):
            self.store.read('../invalid')
        item = self.store.save(dict(name='旧版', card={'type': '技能卡'}))
        (self.store.folder / ('0' * 32 + '.json')).write_text('{', encoding='utf-8')
        self.assertEqual(self.store.catalog()['items'], [item])
        self.assertEqual(len(self.store.catalog()['errors']), 1)

    def test_legacy_tts_preserves_references(self):
        legacy = {'config': {'scriptConfig': {'id': 'old', 'enabled': True}},
                  'GMNotes': '{"id":"old","signatures":[{"base":1}]}'}
        card = dict(type='调查员', tts_script=legacy, filename='old.card', code='old')
        key = self.store.save(dict(name='旧版调查员', card=card))['id']
        saved = self.store.read(key)['card']
        self.assertNotIn('code', saved)
        self.assertNotIn('filename', saved)
        self.assertEqual(saved['tts_script']['config']['scriptConfig'], {'enabled': True})
        self.assertEqual(json.loads(saved['tts_script']['GMNotes']), {'signatures': [{'base': 1}]})
        self.assertEqual(legacy['config']['scriptConfig']['id'], 'old')

    def test_enemy_replacement_export(self):
        item = self.store.save(self.payload)
        card = self.store.read(item['id'])['card']
        card['build_code'] = ':new:001'
        wm = Mock()
        wm.font_manager.lang = 'zh'
        converter = Card2ArkhamDBConverter(card, {'filename': '新卡.card'}, 'new', wm, use_build_code=True)
        self.assertTrue(converter.convert()[0]['replacement'])
