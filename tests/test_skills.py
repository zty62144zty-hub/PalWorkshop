"""Validate the bundled Chinese skill catalogues without a game or save files."""
import json
from pathlib import Path
import unittest


CATALOGUE = Path(__file__).resolve().parents[1] / "palworkshop"


def _unique_keys(pairs):
    if len({key.casefold() for key, _ in pairs}) != len(pairs):
        raise ValueError("Duplicate skill ID or field")
    return dict(pairs)


def _load(name):
    return json.loads((CATALOGUE / name).read_text(encoding="utf-8"),
                      object_pairs_hook=_unique_keys)


class SkillTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.passives = _load("passives.json")
        cls.actives = _load("actives.json")

    def test_catalogues_are_localized(self):
        # Steam build 27199634. Ignore internal skills without a Chinese name.
        self.assertGreaterEqual(len(self.passives), 132)
        self.assertGreaterEqual(len(self.actives), 347)
        for table in (self.passives, self.actives):
            for key, row in table.items():
                with self.subTest(skill=key):
                    self.assertRegex(key, r"^[A-Za-z0-9_]+$")
                    fields = [row["name"], row["effect"]] if table is self.passives else [row]
                    for text in fields:
                        self.assertIsInstance(text, str)
                        self.assertRegex(text, r"[\u3400-\u9fff]")
                        self.assertNotRegex(text, r"[<>{}]|EffectValue|zh-Hans Text")
                        self.assertEqual(text.strip(), text)

    def test_black_griffon_example(self):
        for key, name, effect in [
            ("PAL_ALLAttack_up3", "鬼神", "攻击 +30%，防御 +5%"),
            ("Witch", "魔女", "暗属性攻击伤害 +30%，冰属性攻击伤害 +30%"),
            ("Legend", "传说", "攻击 +20%，防御 +20%，移动速度 +20%"),
            ("Invader", "侵略者", "暗属性攻击伤害 +30%，龙属性攻击伤害 +30%"),
        ]:
            with self.subTest(skill=key):
                self.assertEqual(self.passives[key]["name"], name)
                self.assertEqual(self.passives[key]["effect"], effect)

    def test_effect_direction_and_targets(self):
        self.assertIn("冷却时间 -30%", self.passives["CoolTimeReduction_Up_1"]["effect"])
        self.assertIn("冷却时间 +15%", self.passives["CoolTimeReduction_Down_1"]["effect"])
        self.assertIn("玩家攻击 +10%", self.passives["TrainerATK_UP_1"]["effect"])
        self.assertIn("受到的火属性伤害 -10%", self.passives["ElementResist_Fire_1_PAL"]["effect"])
        self.assertIn("产蛋速度 +100%", self.passives["Test_PalEgg_HatchingSpeed_Up"]["effect"])
        self.assertIn("产蛋速度 +50%", self.passives["GYM_BlackGriffon_otomo"]["effect"])
        self.assertIn("夜间不睡觉", self.passives["Nocturnal"]["effect"])

    def test_equipped_skills_use_save_spelling(self):
        for key, name in [
            ("AirCanon", "空气弹"),
            ("Unique_PinkCat_CatPunch", "喵喵拳"),
            ("SandTornado", "沙尘旋风"),
            ("WindCutter", "风刃"),
            ("MudShot", "泥浆投掷"),
            ("SeedMachinegun", "种子机关枪"),
            ("DragonMeteor", "龙彗星"),
            ("Unique_ScorpionMan_Uppercut", "升虫拳"),
            ("Unique_OctopursGirl_InkJet", "墨沫头槌"),
        ]:
            with self.subTest(skill=key):
                self.assertEqual(self.actives[key], name)


if __name__ == "__main__":
    unittest.main()
