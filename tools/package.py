# -*- coding: utf-8 -*-
"""打包安卓 / iOS 两个可直接导入 AScript 的 zip。

作者：TG @ziixiix（https://t.me/ziixiix）

用法：python tools/package.py
输出：dist/qishui-ascript-android-v<版本>.zip
      dist/qishui-ascript-ios-v<版本>.zip
每个 zip 内只有一个顶层文件夹 reward_script/，其根目录就是
__init__.py，解压后整文件夹放到对应位置即可，不用再套一层。
"""

import os
import re
import zipfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PROJECT_NAME = "qishui-ascript"  # zip 文件名前缀
FOLDER_NAME = "reward_script"  # zip 内工程文件夹名，不能带连字符，AScript 按 Python 包加载
INCLUDE_SUFFIXES = (".py", ".md", ".txt", ".png", ".jpg", ".json", ".gitkeep")


def read_version():
    core_path = os.path.join(ROOT, "android", "reward_core.py")
    with open(core_path, "r", encoding="utf-8") as fh:
        match = re.search(r'^VERSION\s*=\s*"([^"]+)"', fh.read(), re.M)
    if not match:
        raise SystemExit("在 reward_core.py 里找不到 VERSION")
    return match.group(1)


def package(platform, version):
    source_dir = os.path.join(ROOT, platform)
    dist_dir = os.path.join(ROOT, "dist")
    os.makedirs(dist_dir, exist_ok=True)
    zip_name = "%s-%s-v%s.zip" % (PROJECT_NAME, platform, version)
    zip_path = os.path.join(dist_dir, zip_name)
    count = 0
    with zipfile.ZipFile(zip_path, "w", zipfile.ZIP_DEFLATED) as archive:
        for dirpath, dirnames, filenames in os.walk(source_dir):
            dirnames[:] = [d for d in dirnames if d != "__pycache__"]
            for filename in sorted(filenames):
                if not filename.endswith(INCLUDE_SUFFIXES):
                    continue
                full_path = os.path.join(dirpath, filename)
                rel_path = os.path.relpath(full_path, source_dir)
                archive.write(full_path, os.path.join(FOLDER_NAME, rel_path))
                count += 1
    print("%s（%d 个文件）" % (zip_path, count))
    return zip_path


def main():
    version = read_version()
    for platform in ("android", "ios"):
        package(platform, version)


if __name__ == "__main__":
    main()
