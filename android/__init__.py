# -*- coding: utf-8 -*-
"""
汽水时长助手 · 安卓版入口

作者：TG @ziixiix（https://t.me/ziixiix）

本文件只做一件事：把 AScript 安卓 API 适配成 reward_core.py 需要的
Driver 接口。流程判定、点击白名单、停止条件都在共用核心里，
与 iOS 版完全一致。改配置请改 config.py，不要改这里。

运行方式：把整个 android 文件夹改名为 reward_script 放到手机
/sdcard/airscript/model/ 下，在 AScript「工程管理」里点运行。
工程文件夹名不要带连字符，AScript 按 Python 包加载，带 - 的名字导入会失败。
AScript 工程入口约定为 __init__.py 且主体直接写在顶层，不要加
if __name__ == "__main__" 判断。
"""

try:
    import config as user_config
    import reward_core
except ImportError:  # 以包形式加载时的兜底
    from . import config as user_config
    from . import reward_core


class AndroidDriver(object):
    """AScript 安卓适配层：无障碍点击 + OCR 全屏快照。"""

    def __init__(self, cfg):
        from ascript.android import action, system
        from ascript.android.screen import Ocr
        from ascript.android.system import Device

        self._action = action
        self._system = system
        self._ocr = Ocr
        self._device = Device
        self._cfg = cfg
        self._size = None

    def prepare(self):
        engine = self._cfg.get("ocr_engine") or "paddle"
        try:
            self._ocr.set_engine(engine)
        except Exception as exc:
            print("[汽水时长助手][准备] 设置 OCR 引擎 %s 失败，继续用默认引擎：%s"
                  % (engine, exc))
        for name in ("keep_screen_on", "wake_up"):
            try:
                getattr(self._device, name)()
            except Exception:
                pass

    def size(self):
        if self._size:
            return self._size
        try:
            display = self._device.display()
            width = int(display.widthPixels)
            height = int(display.heightPixels)
            if width > 0 and height > 0:
                self._size = (width, height)
                return self._size
        except Exception:
            pass
        self._size = tuple(self._cfg.get("fallback_size") or (1080, 2400))
        print("[汽水时长助手][准备] 取不到屏幕尺寸，使用兜底尺寸 %s" % (self._size,))
        return self._size

    def launch(self):
        package = self._cfg.get("app_package") or "com.luna.music"
        self._system.open(package)

    def scan(self):
        try:
            return self._ocr.find_all() or []
        except Exception as exc:
            print("[汽水时长助手][扫描] OCR 失败，本轮按无文字处理：%s" % exc)
            return []

    def tap(self, x, y):
        self._action.click(int(x), int(y))

    def back(self):
        try:
            self._action.Key.back()
        except Exception:
            width, height = self.size()
            self._action.slide(int(width * 0.02), int(height * 0.5),
                               int(width * 0.7), int(height * 0.5), dur=300)

    def foreground_ok(self):
        try:
            current = self._system.get_foreground_app()
        except Exception:
            return None
        if not current:
            return None
        package = self._cfg.get("app_package") or "com.luna.music"
        return package in str(current)


def main():
    cfg = dict(user_config.CONFIG)
    try:
        driver = AndroidDriver(cfg)
    except ImportError as exc:
        print("[汽水时长助手][启动] 没找到 AScript 安卓模块，请在安卓版 "
              "AScript App 里运行本工程，不要用电脑 Python 直接跑。详情：%s" % exc)
        return
    try:
        reward_core.Runner(driver, cfg).run()
    except ValueError as exc:
        print("[汽水时长助手][启动] %s" % exc)
    except KeyboardInterrupt:
        print("[汽水时长助手][结束] 已手动停止")


main()
