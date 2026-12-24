# -*- coding: utf-8 -*-
"""汽水时长助手核心逻辑单元测试（零真机依赖）。

运行：python -m unittest discover -s tests -v
"""

import hashlib
import importlib.util
import os
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def load_core():
    path = os.path.join(ROOT, "android", "reward_core.py")
    spec = importlib.util.spec_from_file_location("reward_core", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


core = load_core()
CFG = core.merge_config({})
W, H = 1080, 2400


def hits(*items):
    """items: (文字, x比例, y比例)"""
    raw = [{"text": text, "center_x": rx * W, "center_y": ry * H}
           for text, rx, ry in items]
    return core.normalize_hits(raw, W, H)


HOME = hits(("免", 0.94, 0.06), ("首页", 0.15, 0.95), ("我的", 0.85, 0.95))
AD = hits(("广告", 0.10, 0.05), ("12秒后领取", 0.85, 0.05))
CLAIM_SUCCESS = hits(("领取成功", 0.85, 0.06))
CLAIM_REWARD = hits(("领取奖励", 0.50, 0.55))
QUOTA = hits(("今日额度已领完，明天再来", 0.50, 0.50))


class ClassifyTest(unittest.TestCase):
    def test_home(self):
        self.assertEqual(core.classify(HOME, CFG)[0], "home")

    def test_ad_countdown(self):
        state, _hit, seconds = core.classify(AD, CFG)
        self.assertEqual(state, "ad")
        self.assertEqual(seconds, 12)

    def test_claim_stages(self):
        self.assertEqual(core.classify(CLAIM_SUCCESS, CFG)[0], "claim_success")
        self.assertEqual(core.classify(CLAIM_REWARD, CFG)[0], "claim_reward")

    def test_quota_beats_everything(self):
        mixed = hits(("领取奖励", 0.5, 0.55), ("今日已领完", 0.5, 0.4))
        self.assertEqual(core.classify(mixed, CFG)[0], "quota")

    def test_retention_vs_live_prompt_are_opposite(self):
        retention = hits(("继续观看", 0.5, 0.55), ("坚持退出", 0.5, 0.65))
        self.assertEqual(core.classify(retention, CFG)[0], "retention")

        live = hits(("继续互动还是退出？", 0.5, 0.45), ("退出", 0.35, 0.55),
                    ("继续互动", 0.65, 0.55))
        state, exit_hit, _d = core.classify(live, CFG)
        self.assertEqual(state, "live_prompt")
        self.assertEqual(exit_hit["text"], "退出")

    def test_bottom_download_text_is_not_claim(self):
        # 广告底部「立即下载」大按钮不能被当成领取入口
        page = hits(("立即下载", 0.5, 0.93), ("广告", 0.1, 0.05))
        self.assertEqual(core.classify(page, CFG)[0], "ad")

    def test_forbidden_words_never_matched(self):
        page = hits(("立即开通会员领取奖励", 0.5, 0.55))
        self.assertIsNone(core.find_hit(page, core.CLAIM_REWARD_WORDS))

    def test_countdown_english_suffix(self):
        page = hits(("18s后", 0.85, 0.05))
        self.assertEqual(core.parse_countdown(page), 18)


class ConfigTest(unittest.TestCase):
    def test_defaults_filled(self):
        cfg = core.merge_config({"target_count": 3})
        self.assertEqual(cfg["target_count"], 3)
        self.assertEqual(cfg["max_rounds"], core.DEFAULTS["max_rounds"])

    def test_bad_ratio_rejected(self):
        with self.assertRaises(ValueError):
            core.merge_config({"entry_point": (1.5, 0.1)})

    def test_unknown_key_rejected(self):
        with self.assertRaises(ValueError):
            core.merge_config({"不存在的选项": 1})


class FakeDriver(object):
    def __init__(self, screens):
        self.screens = list(screens)
        self.taps = []
        self.launches = 0
        self.backs = 0
        self._last = []

    def size(self):
        return (W, H)

    def prepare(self):
        pass

    def launch(self):
        self.launches += 1

    def scan(self):
        if self.screens:
            self._last = self.screens.pop(0)
        return [{"text": h["text"], "center_x": h["x"], "center_y": h["y"]}
                for h in self._last]

    def tap(self, x, y):
        self.taps.append((x, y))

    def back(self):
        self.backs += 1

    def foreground_ok(self):
        return True


class FakeRng(object):
    def randint(self, a, b):
        return 0

    def uniform(self, a, b):
        return 0


def make_runner(driver, **overrides):
    cfg = {"scan_interval": 0.01, "launch_wait": 0, "round_gap_min": 0,
           "round_gap_max": 0, "click_jitter_px": 0, "target_count": 1}
    cfg.update(overrides)
    return core.Runner(driver, cfg, sleep=lambda _s: None, rng=FakeRng())


class RunnerTest(unittest.TestCase):
    def test_full_round_claims_once(self):
        # 首页 -> 点入口 -> 广告 -> 领取成功 -> 领取奖励
        driver = FakeDriver([HOME, AD, AD, CLAIM_SUCCESS, CLAIM_REWARD])
        result = make_runner(driver).run()
        self.assertEqual(result["claimed"], 1)
        # 入口、领取成功、领取奖励共三次点击
        self.assertEqual(len(driver.taps), 3)

    def test_quota_stops_without_tapping(self):
        driver = FakeDriver([QUOTA])
        result = make_runner(driver, target_count=0).run()
        self.assertEqual(result["claimed"], 0)
        self.assertEqual(driver.taps, [])

    def test_dry_run_never_taps(self):
        driver = FakeDriver([HOME])
        result = make_runner(driver, dry_run=True).run()
        self.assertEqual(result["claimed"], 0)
        self.assertEqual(driver.taps, [])
        self.assertEqual(driver.launches, 0)


class DualPlatformTest(unittest.TestCase):
    def test_core_files_identical(self):
        digests = []
        for platform in ("android", "ios"):
            path = os.path.join(ROOT, platform, "reward_core.py")
            with open(path, "rb") as fh:
                digests.append(hashlib.sha256(fh.read()).hexdigest())
        self.assertEqual(digests[0], digests[1],
                         "安卓与 iOS 的 reward_core.py 必须保持一致，改一处要同步另一处")


if __name__ == "__main__":
    unittest.main()
