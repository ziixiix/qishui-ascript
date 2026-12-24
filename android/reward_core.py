# -*- coding: utf-8 -*-
"""
汽水时长助手 · 双端共用核心

作者：TG @ziixiix（https://t.me/ziixiix）

设计说明（本项目的原创部分）：
1. 安卓与 iOS 共用同一份状态机核心，平台差异全部收敛到 Driver 接口，
   两端目录里的 reward_core.py 保持逐字节一致，由单元测试校验。
2. 每轮只做一次全屏 OCR 快照，再在内存里按优先级判定页面状态，
   避免对同一画面反复识别、反复截屏。
3. 点击走白名单加区域双重约束：只点明确允许的文字，且必须落在
   允许的屏幕区域内；下载、购买、开通、放弃奖励等文字一律拒点。
4. 内置校准模式与干跑模式：先看清自己机型上识别到了什么、
   坐标比例是多少，再决定要不要真的开跑。

本文件不 import 任何 ascript 模块，因此可以在电脑上直接跑单元测试。
平台入口（__init__.py）负责把 AScript 的能力适配成下面的 Driver 接口：

    size()            -> (宽, 高)
    prepare()         -> 可选，设置 OCR 引擎、保持亮屏等
    launch()          -> 拉起汽水音乐
    scan()            -> 原始 OCR 结果列表（dict 或带属性的对象均可）
    tap(x, y)         -> 点击坐标
    back()            -> 返回（安卓返回键 / iOS 左滑或关闭点）
    foreground_ok()   -> True / False / None（None 表示无法判断）
"""

import random
import re
import time

VERSION = "0.1.1"

# ---------------------------------------------------------------------------
# 默认配置：用户配置（config.py）只需覆盖想改的项，其余自动补齐。
# ---------------------------------------------------------------------------
DEFAULTS = {
    # 停止条件（三重，任一触发即停）
    "target_count": 0,          # 目标领取次数，0 = 不限
    "max_minutes": 60,          # 最长运行分钟数
    "max_rounds": 100,          # 最大轮数
    "max_idle_rounds": 8,       # 连续空转轮数上限（判定额度用完或入口失效）
    # 节奏
    "scan_interval": 2.0,       # 两次 OCR 扫描的间隔秒数
    "round_gap_min": 2.0,       # 每轮结束后的随机间隔下限
    "round_gap_max": 5.0,       # 每轮结束后的随机间隔上限
    "launch_wait": 4.0,         # 拉起 App 后等待秒数
    "click_jitter_px": 3,       # 点击坐标随机微抖动像素，0 = 关闭
    # 入口（首页「免」字）
    "auto_enter": True,         # False = 半自动，你手动点第一次进广告
    "entry_texts": ("免费听", "免费", "免"),
    "entry_point": (0.937, 0.063),   # OCR 找不到入口时的比例坐标兜底
    "entry_point_alt": None,         # 备选入口比例坐标，如播放页右侧入口
    "manual_wait_seconds": 120,
    "entry_wait_seconds": 10,
    # 页面判定
    "home_markers": ("首页", "发现", "歌单", "我的"),
    "home_wait_seconds": 30,
    "popup_close_point": None,       # 弹窗只有图形关闭钮时可填比例坐标
    "live_close_point": (0.92, 0.08),  # 直播弹窗找不到「退出」文字时的兜底点
    # 广告等待
    "ad_timeout_seconds": 75,        # 单轮广告默认等待上限
    "ad_hard_cap_seconds": 120,      # 倒计时顺延的绝对上限
    "stall_seconds": 18,             # 倒计时数字停滞多久判定卡死
    "claim_wait_seconds": 8,         # 点「领取成功」后等「领取奖励」弹窗的秒数
    # 调试
    "calibrate": False,   # True = 只打印屏幕尺寸与全部识别文字及比例坐标后退出
    "dry_run": False,     # True = 只判定当前页面状态、不点击，打印后退出
    "debug": False,       # True = 每轮扫描都打印识别到的文字
}

# 永远不点的文字：命中即拒绝，哪怕它出现在允许区域里。
FORBIDDEN_WORDS = (
    "下载", "安装", "购买", "开通", "充值", "续费", "会员价",
    "坚持退出", "放弃", "继续互动", "进入直播", "去看看", "立即参与",
)

# 弹窗关闭类文字（只接受短文本精确匹配，防止误伤正文）。
POPUP_CLOSE_WORDS = (
    "跳过", "关闭", "我知道了", "以后再说", "下次再说", "暂不", "取消",
)

QUOTA_PATTERNS = (
    re.compile(r"今日.*(已领完|领完|额度|上限|已达)"),
    re.compile(r"(额度|次数).*(已用完|用完|已达上限)"),
    re.compile(r"明天再来"),
    re.compile(r"已达.*(上限|限额)"),
)

COUNTDOWN_RE = re.compile(r"(\d{1,3})\s*(?:秒|s|S)\s*后")
COUNTDOWN_FALLBACK_RE = re.compile(r"(\d{1,3})\s*秒")

LIVE_ROOM_MARKERS = ("说点什么", "更多直播", "在线观众", "直播间人数")
LIVE_EXIT_WORDS = ("退出互动", "退出直播间", "不感兴趣", "退出", "取消", "关闭")
CLAIM_REWARD_WORDS = ("领取奖励", "立即领取", "领取时长")
CLAIM_SUCCESS_WORDS = ("领取成功",)


# ---------------------------------------------------------------------------
# 配置校验
# ---------------------------------------------------------------------------
def merge_config(user_config):
    """合并用户配置与默认值，并做启动校验。配置有误直接抛 ValueError。"""
    cfg = dict(DEFAULTS)
    if user_config:
        unknown = [k for k in user_config if k not in DEFAULTS and k not in
                   ("app_package", "app_bundle_id", "ocr_engine", "fallback_size")]
        if unknown:
            raise ValueError("config.py 里有不认识的配置项：%s" % ", ".join(sorted(unknown)))
        cfg.update(user_config)

    problems = []
    for key in ("target_count", "max_rounds", "max_idle_rounds"):
        if not isinstance(cfg[key], int) or cfg[key] < 0:
            problems.append("%s 必须是非负整数" % key)
    for key in ("max_minutes", "scan_interval", "ad_timeout_seconds",
                "ad_hard_cap_seconds", "home_wait_seconds"):
        if not isinstance(cfg[key], (int, float)) or cfg[key] <= 0:
            problems.append("%s 必须是正数" % key)
    if cfg["round_gap_min"] > cfg["round_gap_max"]:
        problems.append("round_gap_min 不能大于 round_gap_max")
    if cfg["ad_hard_cap_seconds"] < cfg["ad_timeout_seconds"]:
        problems.append("ad_hard_cap_seconds 不能小于 ad_timeout_seconds")
    for key in ("entry_point", "entry_point_alt", "popup_close_point", "live_close_point"):
        point = cfg.get(key)
        if point is None:
            continue
        if (not isinstance(point, (tuple, list)) or len(point) != 2
                or not all(isinstance(v, (int, float)) and 0.0 <= v <= 1.0 for v in point)):
            problems.append("%s 必须是 0~1 之间的 (x比例, y比例)" % key)
    if problems:
        raise ValueError("配置有误：\n- " + "\n- ".join(problems))
    return cfg


# ---------------------------------------------------------------------------
# OCR 结果归一化与查找
# ---------------------------------------------------------------------------
def _field(item, name):
    if isinstance(item, dict):
        return item.get(name)
    return getattr(item, name, None)


def normalize_hits(raw_items, width, height):
    """把各平台 OCR 的原始返回统一成带比例坐标的 dict 列表。"""
    hits = []
    if not raw_items or width <= 0 or height <= 0:
        return hits
    for item in raw_items:
        text = _field(item, "text")
        cx = _field(item, "center_x")
        cy = _field(item, "center_y")
        if not text or cx is None or cy is None:
            continue
        text = str(text).strip()
        if not text:
            continue
        hits.append({
            "text": text,
            "x": float(cx),
            "y": float(cy),
            "rx": float(cx) / width,
            "ry": float(cy) / height,
        })
    hits.sort(key=lambda h: (h["y"], h["x"]))
    return hits


def _in_zone(hit, zone):
    if zone is None:
        return True
    return zone[0] <= hit["rx"] <= zone[2] and zone[1] <= hit["ry"] <= zone[3]


def _is_forbidden(text):
    return any(word in text for word in FORBIDDEN_WORDS)


def find_hit(hits, words, zone=None, exact=False):
    """按 words 的优先级找第一个命中的文字；拒点词一律跳过。

    exact=True 时要求整段文字与目标相等（弹窗关闭钮这类短文本用）。
    例外：精确等于弹窗关闭词的文字即使含拒点子串也放行（如「暂不开通」
    不在关闭词表里，仍会被拒；「取消」本身不在拒点表里，正常放行）。
    """
    for word in words:
        for hit in hits:
            if not _in_zone(hit, zone):
                continue
            if exact:
                if hit["text"] != word:
                    continue
            elif word not in hit["text"]:
                continue
            if _is_forbidden(hit["text"]) and hit["text"] not in POPUP_CLOSE_WORDS:
                continue
            return hit
    return None


def parse_countdown(hits):
    """从屏幕上半部解析广告倒计时秒数，解析不到返回 None。"""
    for hit in hits:
        if hit["ry"] > 0.35:
            continue
        match = COUNTDOWN_RE.search(hit["text"])
        if match:
            seconds = int(match.group(1))
            if 0 <= seconds <= 300:
                return seconds
    for hit in hits:
        if hit["ry"] > 0.20:
            continue
        match = COUNTDOWN_FALLBACK_RE.search(hit["text"])
        if match:
            seconds = int(match.group(1))
            if 0 <= seconds <= 300:
                return seconds
    return None


# ---------------------------------------------------------------------------
# 页面状态判定：一次快照、按优先级出结论。
# 返回 (状态, 关键命中或 None, 附加信息)
# 状态：quota / claim_reward / live_prompt / retention / claim_success /
#       live_room / ad / home / unknown
# ---------------------------------------------------------------------------
def classify(hits, cfg):
    for hit in hits:
        for pattern in QUOTA_PATTERNS:
            if pattern.search(hit["text"]):
                return ("quota", hit, None)

    hit = find_hit(hits, CLAIM_REWARD_WORDS, zone=(0.03, 0.15, 0.97, 0.85))
    if hit:
        return ("claim_reward", hit, None)

    texts = [h["text"] for h in hits]
    if any("继续互动" in t for t in texts) or (
            any("进入直播间" in t for t in texts) and any("退出" in t for t in texts)):
        exit_hit = find_hit(hits, LIVE_EXIT_WORDS, zone=(0.03, 0.15, 0.97, 0.85))
        return ("live_prompt", exit_hit, None)

    hit = find_hit(hits, ("继续观看",), zone=(0.03, 0.15, 0.97, 0.80))
    if hit:
        return ("retention", hit, None)

    hit = find_hit(hits, CLAIM_SUCCESS_WORDS, zone=(0.0, 0.0, 1.0, 0.35))
    if hit:
        return ("claim_success", hit, None)

    hit = find_hit(hits, LIVE_ROOM_MARKERS)
    if hit:
        return ("live_room", hit, None)

    seconds = parse_countdown(hits)
    if seconds is not None:
        return ("ad", None, seconds)
    hit = find_hit(hits, ("奖励将在", "观看完整", "广告"), zone=(0.0, 0.0, 1.0, 0.25))
    if hit:
        return ("ad", hit, None)

    bottom = [h for h in hits if h["ry"] > 0.82]
    marker_count = sum(
        1 for marker in cfg["home_markers"]
        if any(marker == h["text"] or marker in h["text"] for h in bottom))
    entry_hit = find_hit(hits, cfg["entry_texts"], zone=(0.50, 0.0, 1.0, 0.22))
    if marker_count >= 2 or (marker_count >= 1 and entry_hit):
        return ("home", entry_hit, None)

    return ("unknown", None, None)


AD_STATES = ("ad", "claim_reward", "claim_success", "retention",
             "live_prompt", "live_room")


# ---------------------------------------------------------------------------
# 状态机
# ---------------------------------------------------------------------------
class Runner(object):
    def __init__(self, driver, user_config=None, sleep=time.sleep,
                 clock=time.time, rng=None):
        self.driver = driver
        self.cfg = merge_config(user_config)
        self.sleep = sleep
        self.clock = clock
        self.rng = rng or random
        self.claimed = 0
        self.rounds = 0
        self.idle_rounds = 0
        self._last_relaunch = 0.0
        self._width = 0
        self._height = 0

    # -- 基础动作 -----------------------------------------------------------
    def log(self, state, message):
        print("[汽水时长助手][%s] %s" % (state, message))

    def scan(self):
        self._width, self._height = self.driver.size()
        hits = normalize_hits(self.driver.scan(), self._width, self._height)
        if self.cfg["debug"]:
            self.log("扫描", "识别到 %d 段文字：%s" % (
                len(hits), " / ".join(h["text"] for h in hits[:30])))
        return hits

    def tap_xy(self, x, y, label):
        if self.cfg["dry_run"]:
            self.log("干跑", "本应点击「%s」(%d, %d)，干跑模式跳过" % (label, x, y))
            return False
        jitter = self.cfg["click_jitter_px"]
        if jitter:
            x += self.rng.randint(-jitter, jitter)
            y += self.rng.randint(-jitter, jitter)
        x = max(1, min(int(x), max(1, self._width - 1)))
        y = max(1, min(int(y), max(1, self._height - 1)))
        self.log("点击", "%s (%d, %d)" % (label, x, y))
        self.driver.tap(x, y)
        return True

    def tap_hit(self, hit, label=None):
        return self.tap_xy(hit["x"], hit["y"], label or hit["text"])

    def tap_ratio(self, point, label):
        return self.tap_xy(point[0] * self._width, point[1] * self._height, label)

    def dismiss_popup(self, hits):
        hit = find_hit(hits, POPUP_CLOSE_WORDS, exact=True)
        if hit and len(hit["text"]) <= 6:
            self.tap_hit(hit, "关闭弹窗「%s」" % hit["text"])
            self.sleep(1.0)
            return True
        return False

    def ensure_foreground(self):
        """App 被广告跳走时拉回来。返回 True 表示刚拉回过。"""
        try:
            ok = self.driver.foreground_ok()
        except Exception:
            ok = None
        if ok is False and self.clock() - self._last_relaunch > 10:
            self.log("拉回", "汽水音乐不在前台，重新拉起")
            self._last_relaunch = self.clock()
            self.driver.launch()
            self.sleep(self.cfg["launch_wait"])
            return True
        return False

    # -- 校准 / 干跑 ---------------------------------------------------------
    def report_once(self):
        hits = self.scan()
        state, _hit, detail = classify(hits, self.cfg)
        self.log("校准", "屏幕 %dx%d，当前判定状态：%s%s" % (
            self._width, self._height, state,
            "（倒计时 %s 秒）" % detail if detail is not None else ""))
        for hit in hits:
            self.log("校准", "「%s」比例坐标 (%.3f, %.3f)" % (
                hit["text"], hit["rx"], hit["ry"]))
        if not hits:
            self.log("校准", "没有识别到任何文字，请检查录屏/图色权限与 OCR 引擎")
        return state

    # -- 等待进入可操作页面 ---------------------------------------------------
    def wait_actionable(self):
        """等到首页或广告相关页面。返回 (状态, hits)，超时返回 (unknown, hits)。"""
        deadline = self.clock() + self.cfg["home_wait_seconds"]
        hits = []
        unknown_streak = 0
        while self.clock() < deadline:
            hits = self.scan()
            state, _hit, _detail = classify(hits, self.cfg)
            if state == "home" or state == "quota" or state in AD_STATES:
                return (state, hits)
            if self.dismiss_popup(hits):
                unknown_streak = 0
                continue
            unknown_streak += 1
            if unknown_streak == 3 and self.cfg["popup_close_point"]:
                self.tap_ratio(self.cfg["popup_close_point"], "弹窗图形关闭钮（配置坐标）")
                unknown_streak = 0
            self.ensure_foreground()
            self.sleep(self.cfg["scan_interval"])
        return ("unknown", hits)

    # -- 进入广告 -------------------------------------------------------------
    def _wait_entered(self):
        """点完入口后确认是否真的进了广告页。"""
        deadline = self.clock() + self.cfg["entry_wait_seconds"]
        non_home_streak = 0
        while self.clock() < deadline:
            hits = self.scan()
            state, _hit, _detail = classify(hits, self.cfg)
            if state in AD_STATES or state == "quota":
                return state
            if state == "home":
                non_home_streak = 0
            else:
                # 广告加载页常常没有可识别文字，连续两次不是首页即视为已进入，
                # 交给广告等待阶段继续判定，卡住也有超时兜底。
                non_home_streak += 1
                if non_home_streak >= 2:
                    return "ad"
            self.sleep(self.cfg["scan_interval"])
        return None

    def enter_ad(self, home_hits):
        if not self.cfg["auto_enter"]:
            self.log("入口", "半自动模式：请手动点「免」进入广告，等待中…")
            deadline = self.clock() + self.cfg["manual_wait_seconds"]
            while self.clock() < deadline:
                state, _hit, _d = classify(self.scan(), self.cfg)
                if state in AD_STATES or state == "quota":
                    return state
                self.sleep(self.cfg["scan_interval"])
            return None

        attempts = []
        entry_hit = find_hit(home_hits, self.cfg["entry_texts"],
                             zone=(0.50, 0.0, 1.0, 0.22))
        if entry_hit:
            attempts.append(("hit", entry_hit))
        attempts.append(("ratio", self.cfg["entry_point"]))
        if self.cfg["entry_point_alt"]:
            attempts.append(("ratio", self.cfg["entry_point_alt"]))

        for kind, target in attempts:
            if kind == "hit":
                self.tap_hit(target, "入口「%s」" % target["text"])
            else:
                self.tap_ratio(target, "入口比例坐标")
            state = self._wait_entered()
            if state:
                return state
            self.log("入口", "这次点击没有进入广告，换下一个入口位置再试")
            _state, home_hits = self.wait_actionable()
            if _state == "quota":
                return "quota"
            if _state in AD_STATES:
                return _state
            if _state != "home":
                return None
        return None

    # -- 广告等待与领取 ---------------------------------------------------------
    def _claim_after_success(self):
        """已点「领取成功」，等「领取奖励」弹窗并点掉。"""
        deadline = self.clock() + self.cfg["claim_wait_seconds"]
        while self.clock() < deadline:
            hits = self.scan()
            state, hit, _d = classify(hits, self.cfg)
            if state == "claim_reward":
                self.tap_hit(hit, "领取奖励")
                self.sleep(1.5)
                return "claimed"
            if state == "quota":
                return "claimed_quota"
            if state in ("home", "ad"):
                return "claimed"
            self.sleep(self.cfg["scan_interval"])
        # 「领取成功」已经点过，弹窗没等到也按已领取计，避免重复进同一轮。
        return "claimed"

    def watch_and_claim(self):
        cfg = self.cfg
        hard_deadline = self.clock() + cfg["ad_hard_cap_seconds"]
        deadline = min(hard_deadline, self.clock() + cfg["ad_timeout_seconds"])
        last_countdown = None
        stall_since = None
        home_since = None
        live_back_tries = 0
        last_popup_action = 0.0

        while self.clock() < deadline:
            hits = self.scan()
            state, hit, detail = classify(hits, cfg)
            now = self.clock()

            if state == "quota":
                return "quota"

            if state == "claim_reward":
                self.tap_hit(hit, "领取奖励")
                self.sleep(1.5)
                return "claimed"

            if state == "claim_success":
                self.tap_hit(hit, "领取成功")
                self.sleep(1.0)
                return self._claim_after_success()

            if state == "retention" and now - last_popup_action > 4:
                # 短剧/视频广告的挽留弹窗：点「继续观看」才能拿到奖励。
                self.tap_hit(hit, "继续观看")
                last_popup_action = now
                deadline = min(hard_deadline, max(deadline, now + 25))
            elif state == "live_prompt" and now - last_popup_action > 4:
                # 直播互动弹窗与挽留弹窗操作相反：只点退出，绝不点继续。
                if hit:
                    self.tap_hit(hit, "退出直播互动")
                else:
                    self.tap_ratio(cfg["live_close_point"], "直播弹窗关闭点（配置坐标）")
                last_popup_action = now
            elif state == "live_room" and now - last_popup_action > 4:
                self.log("直播间", "误入直播间，退出中（第 %d 次）" % (live_back_tries + 1))
                self.driver.back()
                live_back_tries += 1
                last_popup_action = now
                if live_back_tries >= 3:
                    self.driver.launch()
                    self.sleep(cfg["launch_wait"])
                    live_back_tries = 0
            elif state == "ad":
                home_since = None
                if detail is not None:
                    if detail == last_countdown:
                        if stall_since is None:
                            stall_since = now
                        elif now - stall_since >= cfg["stall_seconds"]:
                            self.log("广告", "倒计时停在 %d 秒超过 %d 秒，判定卡死，本轮放弃"
                                     % (detail, cfg["stall_seconds"]))
                            return "idle"
                    else:
                        last_countdown = detail
                        stall_since = None
                    deadline = min(hard_deadline,
                                   max(deadline, now + detail + 6))
            elif state == "home":
                if home_since is None:
                    home_since = now
                elif now - home_since >= 6:
                    self.log("广告", "已回到首页且没有领取入口，本轮未领到")
                    return "idle"
            else:  # unknown
                if not self.dismiss_popup(hits):
                    if self.ensure_foreground():
                        deadline = min(hard_deadline, deadline + cfg["launch_wait"])

            self.sleep(cfg["scan_interval"])

        self.log("广告", "等待超过上限，本轮放弃")
        return "idle"

    # -- 主循环 -----------------------------------------------------------------
    def one_round(self):
        state, hits = self.wait_actionable()
        if state == "quota":
            return "quota"
        if state in AD_STATES:
            return self.watch_and_claim()
        if state != "home":
            self.log("首页", "等不到首页，重新拉起 App 再试")
            self.driver.launch()
            self.sleep(self.cfg["launch_wait"])
            return "idle"
        entered = self.enter_ad(hits)
        if entered == "quota":
            return "quota"
        if not entered:
            self.log("入口", "没能进入广告，本轮空转")
            return "idle"
        return self.watch_and_claim()

    def run(self):
        cfg = self.cfg
        self.log("启动", "汽水时长助手 v%s，目标 %s，最长 %d 分钟" % (
            VERSION,
            ("%d 次" % cfg["target_count"]) if cfg["target_count"] else "不限次数",
            cfg["max_minutes"]))
        prepare = getattr(self.driver, "prepare", None)
        if prepare:
            prepare()
        if cfg["calibrate"] or cfg["dry_run"]:
            self.report_once()
            return self._summary("校准/干跑完成，未做任何点击")

        self.driver.launch()
        self.sleep(cfg["launch_wait"])
        started = self.clock()
        stop_reason = "达到轮数上限"

        while self.rounds < cfg["max_rounds"]:
            if self.clock() - started >= cfg["max_minutes"] * 60:
                stop_reason = "达到最长运行时间"
                break
            if cfg["target_count"] and self.claimed >= cfg["target_count"]:
                stop_reason = "达到目标领取次数"
                break

            self.rounds += 1
            self.log("轮次", "第 %d 轮（已领取 %d，连续空转 %d）"
                     % (self.rounds, self.claimed, self.idle_rounds))
            result = self.one_round()

            if result in ("claimed", "claimed_quota"):
                self.claimed += 1
                self.idle_rounds = 0
                self.log("领取", "本轮领取成功，累计 %d 次" % self.claimed)
                if result == "claimed_quota":
                    stop_reason = "今日额度已领完"
                    break
            elif result == "quota":
                stop_reason = "今日额度已领完"
                break
            else:
                self.idle_rounds += 1
                if self.idle_rounds >= cfg["max_idle_rounds"]:
                    stop_reason = "连续空转 %d 轮，判定额度用完或入口失效" % self.idle_rounds
                    break

            gap = self.rng.uniform(cfg["round_gap_min"], cfg["round_gap_max"])
            self.sleep(gap)

        return self._summary(stop_reason)

    def _summary(self, reason):
        self.log("结束", "%s。本次共 %d 轮，领取 %d 次" % (reason, self.rounds, self.claimed))
        return {"claimed": self.claimed, "rounds": self.rounds, "reason": reason}
