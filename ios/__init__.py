# -*- coding: utf-8 -*-
"""
汽水时长助手 · iOS 版入口

作者：TG @ziixiix（https://t.me/ziixiix）

本文件只做一件事：把 AScript iOS API 适配成 reward_core.py 需要的
Driver 接口。流程判定、点击白名单、停止条件都在共用核心里，
与安卓版完全一致。改配置请改 config.py，不要改这里。

运行方式：把整个 ios 文件夹改名为 reward_script，用 AScript 的 VS Code 插件同步到 iPhone，
工程文件夹名不要带连字符，AScript 按 Python 包加载，带 - 的名字导入会失败。
或在 AScript App 的工程管理里导入后点运行。iOS 没有安卓那样的
/sdcard 目录，不要照安卓的放法操作。
AScript 工程入口约定为 __init__.py 且主体直接写在顶层，不要加
if __name__ == "__main__" 判断。
"""

try:
    import config as user_config
    import reward_core
except ImportError:  # 以包形式加载时的兜底
    from . import config as user_config
    from . import reward_core


class IOSDriver(object):
    """AScript iOS 适配层：OCR 全屏快照 + 坐标点击。"""

    def __init__(self, cfg):
        from ascript.ios import action, screen, system
        from ascript.ios.screen import Ocr

        self._action = action
        self._screen = screen
        self._system = system
        self._ocr = Ocr
        self._cfg = cfg
        self._size = None

    def prepare(self):
        engine = self._cfg.get("ocr_engine") or "paddle"
        try:
            self._ocr.set_engine(engine)
        except Exception as exc:
            print("[汽水时长助手][准备] 设置 OCR 引擎 %s 失败，继续用默认引擎：%s"
                  % (engine, exc))

    def size(self):
        if self._size:
            return self._size
        try:
            width, height = self._screen.size()
            width, height = int(width), int(height)
            if width > 0 and height > 0:
                self._size = (width, height)
                return self._size
        except Exception:
            pass
        self._size = tuple(self._cfg.get("fallback_size") or (1179, 2556))
        print("[汽水时长助手][准备] 取不到屏幕尺寸，使用兜底尺寸 %s" % (self._size,))
        return self._size

    def launch(self):
        bundle_id = self._cfg.get("app_bundle_id") or "com.soda.music"
        try:
            self._system.app_start(bundle_id=bundle_id)
        except TypeError:
            self._system.app_start(bundle_id)

    def scan(self):
        try:
            return self._ocr.find_all() or []
        except Exception as exc:
            print("[汽水时长助手][扫描] OCR 失败，本轮按无文字处理：%s" % exc)
            return []

    def tap(self, x, y):
        self._action.click(int(x), int(y))

    def back(self):
        # iOS 没有系统返回键：先左边缘右滑，滑不动再点右上角关闭点。
        width, height = self.size()
        try:
            self._action.slide(int(width * 0.02), int(height * 0.5),
                               int(width * 0.75), int(height * 0.5), dur=300)
        except Exception:
            point = self._cfg.get("live_close_point") or (0.92, 0.08)
            self.tap(int(point[0] * width), int(point[1] * height))

    def foreground_ok(self):
        try:
            current = self._system.app_current()
        except Exception:
            return None
        if not current:
            return None
        bundle_id = self._cfg.get("app_bundle_id") or "com.soda.music"
        return bundle_id in str(current)


def main():
    cfg = dict(user_config.CONFIG)
    try:
        driver = IOSDriver(cfg)
    except ImportError as exc:
        print("[汽水时长助手][启动] 没找到 AScript iOS 模块，请在 iOS 版 "
              "AScript 里运行本工程，不要用电脑 Python 直接跑。详情：%s" % exc)
        return
    try:
        reward_core.Runner(driver, cfg).run()
    except ValueError as exc:
        print("[汽水时长助手][启动] %s" % exc)
    except KeyboardInterrupt:
        print("[汽水时长助手][结束] 已手动停止")


main()
