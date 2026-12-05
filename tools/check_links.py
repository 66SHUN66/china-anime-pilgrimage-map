#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
活链巡检：遍历主 HTML 中所有 still / real / stillBackup 及 IMG 引用，
检测可访问性，输出失效与异常清单，不修改任何数据。

用法：
    python tools/check_links.py              # 全部点位图片
    python tools/check_links.py --verified   # 只检已核点位
    python tools/check_links.py --limit 60   # 抽样检测前 N 条
"""
import re, json, pathlib, sys, urllib.request, urllib.error, concurrent.futures, collections

ROOT = pathlib.Path(__file__).resolve().parent.parent
HTML = next((p for p in [ROOT / "次元坐标-中国动漫巡礼地图-全量双图版.html", ROOT / "index.html"] if p.exists()), ROOT / "index.html")
REPORT = ROOT / "_link_report.json"
EXACT = {"同机位", "同建筑", "同街区", "原型", "官方对照"}
UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0 Safari/537.36"


def collect(works, imgs, only_verified=False):
    items = []
    seen = set()
    def add(url, work, spot, field):
        if not url or not url.startswith("http"):
            return
        if url in seen:
            return
        seen.add(url)
        items.append(dict(url=url, work=work, spot=spot, field=field))
    for w in works:
        for s in w["spots"]:
            if only_verified and (s.get("story") or s.get("imageMatch") not in EXACT):
                continue
            add(s.get("still"), w["title"], s["name"], "still")
            add(s.get("real"), w["title"], s["name"], "real")
            add(s.get("stillBackup"), w["title"], s["name"], "stillBackup")
    for k, url in imgs.items():
        add(url, "IMG", k, "img")
    return items


def probe(url):
    req = urllib.request.Request(url, headers={"User-Agent": UA, "Referer": "https://66shun66.github.io/"}, method="GET")
    try:
        with urllib.request.urlopen(req, timeout=8) as r:
            return url, r.status, r.headers.get("Content-Type", "")
    except urllib.error.HTTPError as e:
        return url, e.code, ""
    except Exception as e:
        return url, None, type(e).__name__


def main():
    html = HTML.read_text(encoding="utf-8")
    works = json.loads(re.search(r"const WORKS = (\[.*?\]);\s*\nconst PAIRS", html, re.S).group(1))
    imgs = json.loads([l for l in html.splitlines() if l.startswith("const IMG = ")][0][len("const IMG = "):].rstrip(";"))
    only_verified = "--verified" in sys.argv
    limit = None
    if "--limit" in sys.argv:
        limit = int(sys.argv[sys.argv.index("--limit") + 1])
    items = collect(works, imgs, only_verified)
    if limit:
        items = items[:limit]
    print(f"检测 {len(items)} 条图片链接 ...")
    bad, ok = [], 0
    done = 0
    with concurrent.futures.ThreadPoolExecutor(max_workers=16) as ex:
        futs = {ex.submit(probe, i["url"]): i for i in items}
        for fut in concurrent.futures.as_completed(futs):
            it = futs[fut]
            url, code, ctype = fut.result()
            done += 1
            if code and 200 <= code < 400:
                ok += 1
            else:
                it["status"] = code
                it["ctype"] = ctype
                bad.append(it)
            if done % 100 == 0:
                print(f"  ... {done}/{len(items)}  失效 {len(bad)}")
    dom = collections.Counter(urllib.request.urlparse(b["url"]).netloc for b in bad)
    report = dict(total=len(items), ok=ok, bad=len(bad), bad_by_domain=dict(dom), bad_list=bad)
    REPORT.write_text(json.dumps(report, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"✓ 可访问 {ok}，失效/异常 {len(bad)}，报告写入 {REPORT.name}")
    for b in bad[:20]:
        print("  ✗", b["status"], b["work"], b["spot"], b["field"], b["url"][:80])


if __name__ == "__main__":
    main()
