import base64
import io
import json
import shutil
import tempfile
import threading
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from unittest.mock import patch

from PIL import Image

import server as app_server
from bin import standard_export as se
from bin.workspace_manager import WorkspaceManager


def _make_sample_png_data_url() -> str:
    img = Image.new("RGB", (64, 64), (120, 40, 40))
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    return "data:image/png;base64," + base64.b64encode(buf.getvalue()).decode("ascii")


class StandardExportUnitTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory(prefix="ah_std_export_test_")
        cls.ws_dir = Path(cls.tmp.name) / "ws"
        cls.ws_dir.mkdir(parents=True, exist_ok=True)
        cls.wm = WorkspaceManager(str(cls.ws_dir))

        # Write a real single-sided weakness treachery and a double-sided investigator + asset
        ada_dir = cls.ws_dir / "ada_test"
        ada_dir.mkdir(parents=True, exist_ok=True)
        sample_img = _make_sample_png_data_url()

        cls.inv_card = {
            "type": "调查员",
            "art_version": "1.0",
            "version": "2.0",
            "language": "zh",
            "class": "流浪者",
            "name": "<独特>艾达·王",
            "subtitle": "另一个间谍",
            "attribute": [4, 1, 1, 1],
            "health": 7,
            "horror": 7,
            "traits": ["特工", "侦探"],
            "body": (
                "游戏开始时放置 <t>工作模式</t>。\n"
                "<反应> 回合开始时激活。\n"
                "<旧印> 效果：+1。"
            ),
            "flavor": "“我叫艾达。”",
            "illustrator": "Test Artist",
            "card_number": "diy 006",
            "picture_base64": sample_img,
            "translations": {
                "en": {
                    "front": {"name": "<独特>Ada Wong"},
                }
            },
            "back": {
                "type": "调查员背面",
                "language": "zh",
                "art_version": "1.0",
                "class": "流浪者",
                "name": "<独特>艾达·王",
                "subtitle": "另一个间谍",
                "card_back": {
                    "size": 30,
                    "option": "流浪者(<流浪者>)等级0-5。",
                    "requirement": "战斗模式，百密一疏。",
                    "story": "神秘间谍。",
                },
                "picture_base64": sample_img,
            },
        }
        cls.ds_asset = {
            "type": "支援卡",
            "art_version": "1.0",
            "version": "2.0",
            "language": "zh",
            "class": "中立",
            "name": "战斗模式",
            "subtitle": "开始工作",
            "cost": -1,
            "level": -1,
            "traits": ["工作模式", "激活中"],
            "body": "艾达·王卡组专用。永久。\n你获得 +4 <拳>。",
            "flavor": "台词",
            "illustrator": "Test Artist",
            "card_number": "diy 006-02a",
            "picture_base64": sample_img,
            "back": {
                "type": "支援卡",
                "art_version": "1.0",
                "language": "zh",
                "class": "中立",
                "name": "战斗模式",
                "subtitle": "未激活",
                "cost": -1,
                "level": -1,
                "traits": ["工作模式", "未激活"],
                "body": "艾达·王卡组专用。永久。",
                "flavor": "台词",
                "card_number": "diy 006-02b",
                "picture_base64": sample_img,
            },
        }
        cls.weakness = {
            "type": "诡计卡",
            "art_version": "1.0",
            "version": "2.0",
            "language": "zh",
            "class": "弱点",
            "weakness_type": "弱点",
            "name": "百密一疏",
            "traits": ["疏忽", "损伤"],
            "body": "艾达·王卡组专用。\n【显现】 - 移除一个 <t>工作模式</t>。",
            "flavor": "",
            "illustrator": "Test Artist",
            "card_number": "diy 006-5",
            "picture_base64": sample_img,
            "back": {"type": "玩家卡背", "language": "zh"},
        }

        (ada_dir / "01_inv.card").write_text(json.dumps(cls.inv_card, ensure_ascii=False), encoding="utf-8")
        (ada_dir / "02_asset.card").write_text(json.dumps(cls.ds_asset, ensure_ascii=False), encoding="utf-8")
        (ada_dir / "03_weakness.card").write_text(json.dumps(cls.weakness, ensure_ascii=False), encoding="utf-8")

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def test_parse_arkham_number(self):
        self.assertEqual(se.parse_arkham_number(0), (0, False))
        self.assertEqual(se.parse_arkham_number("0"), (0, False))
        self.assertEqual(se.parse_arkham_number(-1), (None, False))
        self.assertEqual(se.parse_arkham_number("—"), (None, False))
        self.assertEqual(se.parse_arkham_number("-"), (None, False))
        self.assertEqual(se.parse_arkham_number(""), (None, False))
        self.assertEqual(se.parse_arkham_number("X"), (-2, False))
        self.assertEqual(se.parse_arkham_number(-2), (-2, False))
        self.assertEqual(se.parse_arkham_number("3<调查员>"), (3, True))
        self.assertEqual(se.parse_arkham_number("X<调查员>"), (-2, True))

    def test_normalize_arkham_text_all_tokens(self):
        raw = (
            "<启动><反应><快速><免费><调查员>"
            "<脑><书><拳><脚><狂野>"
            "<骷髅><异教徒><石板><古神><触手><旧印><祝福><诅咒>"
            " <t>工具</t> 【强制】"
        )
        out = se.normalize_arkham_text(raw)
        for token in (
            "[action]", "[reaction]", "[fast]", "[free]", "[per_investigator]",
            "[willpower]", "[intellect]", "[combat]", "[agility]", "[wild]",
            "[skull]", "[cultist]", "[tablet]", "[elder_thing]", "[auto_fail]",
            "[elder_sign]", "[bless]", "[curse]", "[[工具]]", "<b>强制</b>",
        ):
            self.assertIn(token, out)

    def test_normalize_asset_event_enemy_location_agenda(self):
        event = {
            "type": "事件卡",
            "class": "潜修者",
            "name": "测试事件",
            "cost": -2,
            "submit_icon": ["意志", "狂野"],
            "body": "<启动> <祝福>",
            "language": "zh",
        }
        res_event = se.normalize_standard_card_json(event, self.wm, pack_code="test-pack")[0]
        self.assertEqual(res_event["cost"], -2)
        self.assertEqual(res_event["skill_willpower"], 1)
        self.assertEqual(res_event["skill_wild"], 1)
        self.assertIsNone(res_event["skill_combat"])
        self.assertIn("[action]", res_event["text"])
        self.assertIn("[bless]", res_event["text"])

        zero_asset = {
            "type": "支援卡",
            "class": "中立",
            "name": "零费支援",
            "cost": 0,
            "health": 0,
            "horror": -1,
            "language": "zh",
        }
        res_asset = se.normalize_standard_card_json(zero_asset, self.wm, pack_code="test-pack")[0]
        self.assertEqual(res_asset["cost"], 0)
        self.assertEqual(res_asset["health"], 0)
        self.assertIsNone(res_asset["sanity"])

        enemy = {
            "type": "敌人卡",
            "name": "测试敌人",
            "attack": "X",
            "enemy_health": "3<调查员>",
            "evade": "—",
            "enemy_damage": 0,
            "enemy_damage_horror": 2,
            "language": "zh",
        }
        res_enemy = se.normalize_standard_card_json(enemy, self.wm, pack_code="test-pack")[0]
        self.assertEqual(res_enemy["enemy_fight"], -2)
        self.assertEqual(res_enemy["health"], 3)
        self.assertTrue(res_enemy["health_per_investigator"])
        self.assertIsNone(res_enemy["enemy_evade"])
        self.assertEqual(res_enemy["enemy_damage"], 0)
        self.assertEqual(res_enemy["enemy_horror"], 2)

        loc_fixed = {
            "type": "地点卡",
            "name": "固定线索地点",
            "shroud": "0",
            "clues": "2",
            "language": "zh",
            "back": {"type": "地点卡", "location_type": "未揭示", "name": "背面"},
        }
        res_loc_fixed = se.normalize_standard_card_json(loc_fixed, self.wm, pack_code="test-pack")[0]
        self.assertEqual(res_loc_fixed["shroud"], 0)
        self.assertEqual(res_loc_fixed["clues"], 2)
        self.assertTrue(res_loc_fixed["clues_fixed"])
        self.assertTrue(res_loc_fixed["double_sided"])

        loc_per = {
            "type": "地点卡",
            "name": "按人数线索地点",
            "shroud": "X",
            "clues": "1<调查员>",
            "language": "zh",
            "back": {"type": "地点卡", "location_type": "未揭示", "name": "背面"},
        }
        res_loc_per = se.normalize_standard_card_json(loc_per, self.wm, pack_code="test-pack")[0]
        self.assertEqual(res_loc_per["shroud"], -2)
        self.assertEqual(res_loc_per["clues"], 1)
        self.assertFalse(res_loc_per["clues_fixed"])

        agenda = {
            "type": "密谋卡",
            "name": "测试密谋",
            "threshold": "X",
            "language": "zh",
            "back": {"type": "密谋卡", "is_back": True, "name": "密谋背面", "body": "终局"},
        }
        res_agenda = se.normalize_standard_card_json(agenda, self.wm, pack_code="test-pack")[0]
        self.assertEqual(res_agenda["doom"], -2)
        self.assertTrue(res_agenda["double_sided"])

    def test_inspect_related_and_render_single_and_double(self):
        inspect_res = se.inspect_standard_selection(self.wm, card_paths=["ada_test/01_inv.card"])
        self.assertEqual(len(inspect_res["cards"]), 1)
        related_paths = {r["path"] for r in inspect_res["related_cards"]}
        self.assertIn("ada_test/02_asset.card", related_paths)
        self.assertIn("ada_test/03_weakness.card", related_paths)

        # Single-sided render (WebP)
        rendered_weak = se.render_standard_card(
            self.wm, card_path="ada_test/03_weakness.card", image_format="webp"
        )
        self.assertFalse(rendered_weak["double_sided"])
        self.assertTrue(rendered_weak["images"]["front"].startswith("data:image/webp;base64,"))
        self.assertNotIn("back", rendered_weak["images"])
        self.assertIsNone(rendered_weak["filenames"]["back"])

        # Double-sided investigator render (PNG)
        rendered_inv = se.render_standard_card(
            self.wm, card_path="ada_test/01_inv.card", image_format="png"
        )
        self.assertTrue(rendered_inv["double_sided"])
        self.assertEqual(rendered_inv["card"]["real_name"], "Ada Wong")
        self.assertTrue(rendered_inv["card"]["double_sided"])
        self.assertTrue(rendered_inv["images"]["front"].startswith("data:image/png;base64,"))
        self.assertTrue(rendered_inv["images"]["back"].startswith("data:image/png;base64,"))
        self.assertTrue(rendered_inv["filenames"]["back"].endswith("b.png"))

        # Double-sided non-default asset (linked_card + back_link + 2 entries in cards)
        rendered_asset = se.render_standard_card(
            self.wm, card_path="ada_test/02_asset.card", image_format="webp"
        )
        self.assertTrue(rendered_asset["double_sided"])
        self.assertEqual(len(rendered_asset["cards"]), 2)
        self.assertEqual(rendered_asset["cards"][0]["back_link"], rendered_asset["cards"][1]["code"])
        self.assertTrue(rendered_asset["cards"][1]["hidden"])
        self.assertIn("linked_card", rendered_asset["card"])

    def test_flask_endpoints_and_generic_relay(self):
        captured = []

        class Receiver(BaseHTTPRequestHandler):
            def do_GET(self):
                captured.append(("GET", self.path, dict(self.headers), b""))
                self.send_response(200)
                self.end_headers()
                self.wfile.write(b'{"ok":true}')

            def do_POST(self):
                length = int(self.headers.get("Content-Length", "0"))
                body = self.rfile.read(length)
                captured.append(("POST", self.path, dict(self.headers), body))
                self.send_response(201)
                self.end_headers()
                self.wfile.write(b'{"stored":true}')

            def log_message(self, format, *args):
                pass

        httpd = ThreadingHTTPServer(("127.0.0.1", 0), Receiver)
        port = httpd.server_address[1]
        thread = threading.Thread(target=httpd.serve_forever, daemon=True)
        thread.start()
        try:
            with patch.object(app_server, "current_workspace", self.wm):
                client = app_server.app.test_client()

                # Inspect endpoint
                resp = client.post("/api/standard-export/inspect", json={"card_paths": ["ada_test/01_inv.card"]})
                self.assertEqual(resp.status_code, 200)
                self.assertEqual(resp.get_json()["code"], 0)

                # Render endpoint
                resp = client.post(
                    "/api/standard-export/render-card",
                    json={"card_path": "ada_test/03_weakness.card", "image_format": "webp"},
                )
                self.assertEqual(resp.status_code, 200)
                rendered = resp.get_json()["data"]

                # Ping relay with Bearer auth
                resp = client.post(
                    "/api/standard-push/ping",
                    json={
                        "url": f"http://127.0.0.1:{port}/health",
                        "headers": {"Authorization": "Bearer secret-123"},
                    },
                )
                self.assertEqual(resp.status_code, 200)
                self.assertTrue(resp.get_json()["data"]["ok"])
                self.assertEqual(captured[-1][2].get("Authorization"), "Bearer secret-123")

                # Push relay: json-envelope with custom header + meta
                envelope = {
                    "schema": se.SCHEMA_VERSION,
                    "pack": rendered["pack"],
                    "card": rendered["card"],
                    "images": rendered["images"],
                    "meta": {"customFlag": True},
                }
                resp = client.post(
                    "/api/standard-push/relay",
                    json={
                        "url": f"http://127.0.0.1:{port}/ingest",
                        "headers": {"X-Custom-Key": "abc"},
                        "payload_mode": "json-envelope",
                        "envelope": envelope,
                        "filenames": rendered["filenames"],
                    },
                )
                self.assertEqual(resp.status_code, 200)
                self.assertEqual(resp.get_json()["data"]["status"], 201)
                self.assertEqual(captured[-1][2].get("X-Custom-Key"), "abc")
                sent_json = json.loads(captured[-1][3].decode("utf-8"))
                self.assertEqual(sent_json["schema"], "arkham-homebrew-push/v1")
                self.assertEqual(sent_json["meta"], {"customFlag": True})

                # Push relay: multipart-form
                resp = client.post(
                    "/api/standard-push/relay",
                    json={
                        "url": f"http://127.0.0.1:{port}/upload",
                        "headers": {"Authorization": "Bearer mp-token"},
                        "payload_mode": "multipart-form",
                        "envelope": envelope,
                        "filenames": rendered["filenames"],
                    },
                )
                self.assertEqual(resp.status_code, 200)
                self.assertTrue(captured[-1][2].get("Content-Type", "").startswith("multipart/form-data"))
                self.assertIn(b'name="card"', captured[-1][3])
                self.assertIn(b'name="front"', captured[-1][3])
                self.assertIn(b'name="meta"', captured[-1][3])

                # Reject non-http(s) scheme
                bad = client.post("/api/standard-push/ping", json={"url": "file:///etc/passwd"})
                self.assertEqual(bad.status_code, 400)
        finally:
            httpd.shutdown()
            httpd.server_close()

    def test_push_profiles_store_roundtrip_and_sanitization(self):
        with tempfile.TemporaryDirectory() as cfg_dir:
            empty = se.load_push_profiles_store(cfg_dir)
            self.assertEqual(empty, {"profiles": [], "active_profile_id": None})

            saved = se.save_push_profiles_store(
                cfg_dir,
                profiles=[
                    {
                        "id": "p1",
                        "name": "Target One",
                        "endpointUrl": "http://127.0.0.1:4490/push",
                        "pingUrl": "http://127.0.0.1:4490/ping",
                        "authType": "custom-header",
                        "customHeaderName": "X-Test",
                        "customHeaderValue": "val",
                        "payloadMode": "multipart-form",
                        "customMetaJson": '{"targetMod":"sandbox"}',
                        "concurrency": 9,
                        "useProxy": True,
                    },
                    {"id": "p1", "name": "Duplicate Ignored"},
                    {"name": "Missing Id Ignored"},
                ],
                active_profile_id="nonexistent",
            )
            self.assertEqual(len(saved["profiles"]), 1)
            self.assertEqual(saved["profiles"][0]["concurrency"], 1)
            self.assertEqual(saved["active_profile_id"], "p1")

            loaded = se.load_push_profiles_store(cfg_dir)
            self.assertEqual(loaded, saved)

            cfg_file = Path(cfg_dir) / se.PUSH_PROFILES_FILENAME
            self.assertTrue(cfg_file.is_file())


if __name__ == "__main__":
    unittest.main()
