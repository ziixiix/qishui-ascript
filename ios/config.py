# -*- coding: utf-8 -*-
"""
汽水时长助手 · iOS 版用户配置

作者：TG @ziixiix（https://t.me/ziixiix）

只改这里，不用动 __init__.py 和 reward_core.py。
没写在这里的选项会自动用 reward_core.py 里的默认值，
全部选项和说明见那边的 DEFAULTS。
配置项与安卓版同名同义，两端改法一致。
"""

CONFIG = {
    # 平台项
    "app_bundle_id": "com.soda.music",  # iOS 版汽水音乐 Bundle ID
    "ocr_engine": "paddle",             # paddle（准）/ vision（iOS 16+ 原生，快）/ mlkit
    "fallback_size": (1179, 2556),      # 取不到屏幕尺寸时的兜底，按你的机型改

    # 第一次用先把 calibrate 改成 True 跑一遍，
    # 看日志里识别到的文字和比例坐标对不对，再改回 False 正式跑。
    "calibrate": False,
    "dry_run": False,

    # 停止条件：target_count 填 0 表示一直领到今日额度用完
    "target_count": 0,
    "max_minutes": 60,

    # 入口：先靠 OCR 找首页右上角的「免」，找不到才点这个比例坐标。
    # 你的机型入口位置不同时，先校准模式看比例，再改这里；
    # 备选入口填 entry_point_alt，不需要就保持 None。
    "auto_enter": True,
    "entry_point": (0.930, 0.070),
    "entry_point_alt": None,

    # 弹窗只有图形关闭钮、OCR 找不到「关闭」文字时，
    # 把关闭钮的比例坐标填这里，如 (0.85, 0.30)；不需要就保持 None。
    "popup_close_point": None,
}
