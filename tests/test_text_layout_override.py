import tempfile
import unittest

from bin.text_layout_override import extract_text_layout
from bin.workspace_manager import WorkspaceManager


class TextLayoutOverrideTest(unittest.TestCase):
    def test_extract_and_apply_layout_overrides(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            wm = WorkspaceManager(tmpdir)
            card_json = {
                "version": "2.0",
                "type": "支援卡",
                "name": "测试古籍",
                "class": "探求者",
                "cost": 3,
                "traits": ["道具", "书籍"],
                "body": "<动作> 消耗此支援：抽一张牌并发现1个线索。\n这是中间一行独立文本。\n这是最下面一行说明文字。",
                "flavor": "“字里行间藏着秘密。”",
                "illustrator": "Tester",
                "card_number": "12",
                "back": {"type": "玩家卡背"},
            }

            base_card = wm.generate_card_image(card_json, False)
            layout = extract_text_layout(base_card, card_json)
            self.assertGreater(layout["width"], 0)
            self.assertGreater(layout["height"], 0)
            self.assertGreater(len(layout["items"]), 10)
            self.assertGreaterEqual(len(layout["blocks"]), 3)

            title_block = next(b for b in layout["blocks"] if "测试古籍" in b["text"])
            self.assertIn("region_bounds", title_block)
            body_block = next(b for b in layout["blocks"] if "消耗此支援" in b["text"])

            # 1. One-click region centering on title
            center_json = dict(card_json)
            center_json["layout_overrides"] = [
                {
                    "id": "ov_center",
                    "indices": title_block["indices"],
                    "align": "center",
                    "font_size_delta": 2,
                }
            ]
            center_card = wm.generate_card_image(center_json, False)
            center_layout = extract_text_layout(center_card, center_json)
            center_title = next(b for b in center_layout["blocks"] if "测试古籍" in b["text"])
            rb_left, rb_right = title_block["region_bounds"]
            expected_center = (rb_left + rb_right) / 2.0
            actual_center = (center_title["bbox"][0] + center_title["bbox"][2]) / 2.0
            self.assertLess(abs(actual_center - expected_center), 12.0)

            # 2. Scenario A: Inline partial font enlargement inside line 1 -> right neighbors shift, no overlap
            body_items = [it for it in layout["items"] if it["idx"] in set(body_block["indices"])]
            first_line_y = min(it["y"] for it in body_items)
            line1 = sorted([it for it in body_items if abs(it["y"] - first_line_y) < 12], key=lambda i: i["x"])
            self.assertGreaterEqual(len(line1), 6)
            mid_subset = [line1[2]["idx"], line1[3]["idx"]]
            orig_right_x = line1[4]["x"]

            inline_json = dict(card_json)
            inline_json["layout_overrides"] = [
                {
                    "id": "ov_inline",
                    "indices": mid_subset,
                    "font_size_delta": 10,
                }
            ]
            inline_card = wm.generate_card_image(inline_json, False)
            inline_layout = extract_text_layout(inline_card, inline_json)
            item_map = {it["idx"]: it for it in inline_layout["items"]}
            # Neighbor to the right must have shifted right to avoid overlap
            self.assertGreater(item_map[line1[4]["idx"]]["x"], orig_right_x)
            self.assertGreaterEqual(
                item_map[line1[4]["idx"]]["x"],
                item_map[line1[3]["idx"]]["x"] + item_map[line1[3]["idx"]]["w"] - 4.0,
            )

            # 3. Scenario B: Standalone middle line centered + enlarged -> upper line fixed, lower line pushed down
            unique_ys = sorted({round(it["y"] / 14.0) for it in body_items})
            self.assertGreaterEqual(len(unique_ys), 3)
            lines_by_band = []
            for band in unique_ys:
                ln = sorted([it for it in body_items if round(it["y"] / 14.0) == band], key=lambda i: i["x"])
                if ln:
                    lines_by_band.append(ln)
            upper_line, middle_line, lower_line = lines_by_band[0], lines_by_band[1], lines_by_band[2]

            push_json = dict(card_json)
            push_json["layout_overrides"] = [
                {
                    "id": "ov_mid_push",
                    "indices": [it["idx"] for it in middle_line],
                    "align": "center",
                    "font_size_delta": 10,
                }
            ]
            push_card = wm.generate_card_image(push_json, False)
            push_layout = extract_text_layout(push_card, push_json)
            pmap = {it["idx"]: it for it in push_layout["items"]}

            # Upper line must NOT move
            self.assertAlmostEqual(pmap[upper_line[0]["idx"]]["y"], upper_line[0]["y"], places=1)
            # Lower line MUST be pushed down
            self.assertGreater(pmap[lower_line[0]["idx"]]["y"], lower_line[0]["y"] + 8.0)


if __name__ == "__main__":
    unittest.main()
