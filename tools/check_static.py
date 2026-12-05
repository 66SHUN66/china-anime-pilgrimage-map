#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
离线静态校验（不联网、不依赖主 HTML 工程副本），可在本地与 CI 共用。

校验项：
1. data/works.json、pairs.json、images.json 均可被解析；
2. index.html 内联的 WORKS / PAIRS / IMG 与 data/*.json 完全一致；
3. 所有以 assets/ 开头的本地图片引用在磁盘上存在；
4. 统计 anitabi.cn 外链残留数量（仅告警，不阻断构建）。

用法：
    python tools/check_static.py
退出码：0 通过；1 存在不一致或悬空引用。
"""
import re, json, pathlib, sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
INDEX = ROOT / "index.html"
DATA = ROOT / "data"


def extract_const(html, name, kind):
    if kind == "array":
        m = re.search(r"const " + name + r" = (\[.*?\]);\s*\nconst ", html, re.S)
        if not m:
            raise SystemExit(f"✗ index.html 未提取到内联 {name}")
        return json.loads(m.group(1))
    line = [l for l in html.splitlines() if l.startswith("const " + name + " = ")]
    if not line:
        raise SystemExit(f"✗ index.html 未找到 {name} 常量")
    return json.loads(line[0][len("const " + name + " = "):].rstrip(";"))


def main():
    html = INDEX.read_text(encoding="utf-8")

    inline_works = extract_const(html, "WORKS", "array")
    inline_pairs = extract_const(html, "PAIRS", "line")
    inline_imgs = extract_const(html, "IMG", "line")

    problems = []

    # 1. data JSON 可解析 + 与内联一致
    for fname, inline in (("works.json", inline_works),
                           ("pairs.json", inline_pairs),
                           ("images.json", inline_imgs)):
        p = DATA / fname
        try:
            disk = json.loads(p.read_text(encoding="utf-8"))
        except FileNotFoundError:
            problems.append(f"data/{fname} 缺失")
            continue
        except json.JSONDecodeError as e:
            problems.append(f"data/{fname} JSON 解析失败：{e}")
            continue
        if disk != inline:
            problems.append(f"data/{fname} 与 index.html 内联数据不一致，请先运行 sync_data.py")

    # 2. 本地 assets 引用悬空检查
    refs = set(re.findall(r"assets/[A-Za-z0-9_.'/\-]+", html))
    missing = []
    for ref in sorted(refs):
        if not (ROOT / ref).exists():
            missing.append(ref)
    if missing:
        problems.append(f"{len(missing)} 个本地图片引用悬空：" + "、".join(missing[:8]))

    # 3. anitabi 外链残留（仅告警）
    anitabi = len(re.findall(r"https?://(?:www\.)?anitabi\.cn", html))
    print(f"统计：作品 {len(inline_works)}，点位 {sum(len(w.get('spots', [])) for w in inline_works)}，本地图引用 {len(refs)}")
    if anitabi:
        print(f"⚠ anitabi.cn 外链残留 {anitabi} 处（待网络恢复后巡检，不阻断）")

    if problems:
        for p in problems:
            print("✗ " + p)
        sys.exit(1)

    print("✓ 静态校验通过：data 一致、本地资源齐全")


if __name__ == "__main__":
    main()
