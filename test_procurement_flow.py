import json
import unittest
from unittest.mock import patch
import procurement_flow as f
import server


class IntakeTests(unittest.TestCase):
    def collect(self, answers):
        profile, messages, asks = {}, [], []
        for answer in answers:
            messages.append({"role": "user", "content": answer})
            result = f.advance(messages, profile)
            if result:
                text, meta = result
                self.assertEqual(text.count("？"), 1)
                asks.append(meta["ask"])
                messages.append({"role": "assistant", "content": text, "ask": meta["ask"],
                                 "quickReplies": meta["quick_replies"]})
            else:
                asks.append(None)
        return profile, messages, asks

    def test_meeting(self):
        p, _, asks = self.collect(["会议设备","中型（11–20人）","培训讲座","按用途推荐","3-5万元","2间",
                                   "已有显示屏，不能打孔，只能有线连接。"])
        self.assertEqual(asks, ["meeting_capacity","meeting_usage","equipment_types","budget","meeting_rooms","special",None])
        self.assertEqual(p["rooms_count"], "2间")
        self.assertIn("不能打孔", p["special"])

    def test_compound_and_final_confirmation(self):
        p, _, asks = self.collect(["买20台办公笔记本，用于日常办公，16GB内存，总预算12万元，需要三年上门售后","没有其他特殊需求"])
        self.assertEqual(asks, ["special", None])
        self.assertIn("三年上门售后", p["special"])

    def test_invalid_count_and_missing_currency_unit(self):
        p, _, asks = self.collect(["办公设备","打印机","日常办公","按用途推荐","0台","5台","3","5000元","无"])
        self.assertEqual(asks[-5:], ["rooms_count","budget","budget","special",None])
        self.assertEqual(p["budget"],"5000元")

    def test_generate_button_does_not_skip_confirmation(self):
        _, _, asks = self.collect(["生成三档方案","会议设备","生成三档方案"])
        self.assertEqual(asks, ["room_size","meeting_capacity","meeting_capacity"])

    def test_quantity_is_for_purchase(self):
        self.assertNotIn("rooms_count",f.local_facts("用于30人讲座","usage",{}))
        self.assertEqual(f.local_facts("已有3台，另购5台","rooms_count",{})["rooms_count"],"5台")

    def test_separates_existing_and_new_equipment(self):
        facts = f.local_facts("会议室已有85寸显示器，另购2支话筒", "room_size", {})
        self.assertEqual(facts["equipment_types"], ["话筒"])
        self.assertNotIn("capacity", facts)
        self.assertNotIn("rooms_count", facts)

    def test_vague_special_and_conditional_request(self):
        p, _, asks = self.collect(["采购20台办公笔记本，用于日常办公，16GB内存，总预算12万元",
                                   "有", "能否提供三年上门售后？"])
        self.assertEqual(asks, ["special", "special", None])
        self.assertIn("需供应商确认", p["special"])

    def test_no_template_plan_when_offline(self):
        p, ms, _ = self.collect(["买20台办公笔记本，用于日常办公，16GB内存，总预算12万元，需要三年上门售后","无"])
        with patch.dict(server.CONFIG,api_key=""):
            result = list(server.procurement_events(ms,p))
        self.assertIn("三年上门售后",result[-1]["delta"])
        self.assertNotIn("投屏",result[-1]["delta"])

    def test_final_math(self):
        t = {"items":[{"qty":3,"unit_low":100,"unit_high":150}], "requirements_note":"三年售后需在合同中核实"}
        plan = {"tiers":[t]}
        server.price_plan(plan, {"budget":"总预算400元", "special":"三年售后"})
        self.assertEqual(t["total"], "约 300.00–450.00 元")
        self.assertIn("50.00 元",t["scenario"])
        t["items"][0]["unit_high"] = None
        with self.assertRaises(server.InvalidModelReply):
            server.price_plan(plan,{})

    def test_mount_and_signal_must_match_constraints(self):
        req = "不允许在墙上打孔，全程只能有线连接"
        for name in ("吸顶或壁挂音箱", "无线投屏器"):
            with self.assertRaises(server.InvalidModelReply):
                server.check_installation({"name":name}, req)
        server.check_installation({"name":"有线音箱", "spec":"配落地支架，无需壁挂"}, req)


if __name__ == "__main__":
    unittest.main()
