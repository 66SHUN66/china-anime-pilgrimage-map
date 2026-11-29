#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
数据同源同步：以主 HTML 内联数据为唯一来源，生成 GitHub Pages 仓库的 data/*.json
并复制 index.html，最后做一致性校验。

用法：
    python tools/sync_data.py            # 生成 data 与 index.html
    python tools/sync_data.py --check    # 只校验 repo 与主 HTML 是否一致，不写文件
"""
import re, json, pathlib, shutil, sys, hashlib

ROOT = pathlib.Path(__file__).resolve().parent.parent
HTML = ROOT / "次元坐标-中国动漫巡礼地图-全量双图版.html"
REPO = ROOT / "github-repo"
DATA = REPO / "data"

EXACT = {"同机位", "同建筑", "同街区", "原型", "官方对照"}


def extract(html: str):
    works = json.loads(re.search(r"const WORKS = (\[.*?\]);\s*\nconst PAIRS", html, re.S).group(1))
    pairs = json.loads([l for l in html.splitlines() if l.startswith("const PAIRS = ")][0][len("const PAIRS = "):].rstrip(";"))
    imgs = json.loads([l for l in html.splitlines() if l.startswith("const IMG = ")][0][len("const IMG = "):].rstrip(";"))
    return works, pairs, imgs


def stats(works):
    spots = [s for w in works for s in w["spots"]]
    ex = pend = story = un = 0
    for s in spots:
        if s.get("story"):
            story += 1
        elif s.get("imageMatch") in EXACT:
            ex += 1
        elif s.get("imageMatch") == "待核":
            pend += 1
        else:
            un += 1
    return dict(works=len(works), spots=len(spots), provinces=len({s["province"] for s in spots}),
                exact=ex, pending=pend, story=story, unmarked=un)


def main():
    check_only = "--check" in sys.argv
    html = HTML.read_text(encoding="utf-8")
    works, pairs, imgs = extract(html)
    st = stats(works)
    print("主 HTML 统计:", st)

    if check_only:
        DATA.mkdir(parents=True, exist_ok=True)
        old_works = json.loads((DATA / "works.json").read_text(encoding="utf-8"))
        if old_works != works:
            print("✗ works.json 与主 HTML 不一致，请先运行 sync_data.py")
            sys.exit(1)
        if (REPO / "index.html").read_text(encoding="utf-8") != html:
            print("✗ repo/index.html 与主 HTML 不一致")
            sys.exit(1)
        print("✓ 仓库数据与主 HTML 一致")
        return

    DATA.mkdir(parents=True, exist_ok=True)
    for name, obj in (("works.json", works), ("pairs.json", pairs), ("images.json", imgs)):
        (DATA / name).write_text(json.dumps(obj, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    shutil.copyfile(HTML, REPO / "index.html")
    # 同步工程脚本
    repo_tools = REPO / "tools"
    repo_tools.mkdir(parents=True, exist_ok=True)
    for py in (ROOT / "tools").glob("*.py"):
        shutil.copyfile(py, repo_tools / py.name)
    print(f"✓ 已同步 {REPO / 'index.html'}、data/ 与 tools/ （works={st['works']}, spots={st['spots']}）")


if __name__ == "__main__":
    main()
