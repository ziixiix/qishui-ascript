# -*- coding: utf-8 -*-
"""
汽水时长助手 · 安卓版用户配置

作者：TG @ziixiix（https://t.me/ziixiix）

只改这里，不用动 __init__.py 和 reward_core.py。
没写在这里的选项会自动用 reward_core.py 里的默认值，
全部选项和说明见那边的 DEFAULTS。
"""

CONFIG = {
    # 平台项
    "app_package": "com.luna.music",   # 安卓版汽水音乐包名
    "ocr_engine": "paddle",            # paddle（准）或 mlkit（快）
    "fallback_size": (1080, 2400),     # 取不到屏幕尺寸时的兜底，按你的机型改

    # 第一次用先把 calibrate 改成 True 跑一遍，
    # 看日志里识别到的文字和比例坐标对不对，再改回 False 正式跑。
    "calibrate": False,
    "dry_run": False,

    # 停止条件：target_count 填 0 表示一直领到今日额度用完
    "target_count": 0,
    "max_minutes": 60,

    # 入口：先靠 OCR 找首页右上角的「免」，找不到才点这个比例坐标。
    # 你的机型入口不在右上角时，先校准模式看比例，再改这里；
    # 备选入口（例如播放页右侧）填 entry_point_alt，如 (0.790, 0.814)。
    "auto_enter": True,
    "entry_point": (0.937, 0.063),
    "entry_point_alt": None,

    # 弹窗只有图形关闭钮、OCR 找不到「关闭」文字时，
    # 把关闭钮的比例坐标填这里，如 (0.85, 0.30)；不需要就保持 None。
    "popup_close_point": None,
}
