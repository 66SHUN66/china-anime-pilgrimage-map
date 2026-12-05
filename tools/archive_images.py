#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
图片归档：把外链剧照 / 实景图下载到仓库 assets/img/，降低对百度 / anitabi
等第三方图床的长期依赖。默认 dry-run 只列清单；加 --apply 才真正下载并写映射；
再加 --replace 会把主 HTML 中成功归档的外链替换为本地相对路径。

用法：
    python tools/archive_images.py              # 列出待归档图片（不下载）
    python tools/archive_images.py --apply      # 下载到 github-repo/assets/img/
    python tools/archive_images.py --apply --replace   # 下载并回写主 HTML
    python tools/archive_images.py --apply --verified-only

说明：
- 文件名取 URL 哈希，避免重名；映射写 assets/map.json（外链 -> 本地相对路径）。
- 已在 aka.doubaocdn.com 等稳定 CDN 的图片不重复归档。
- 单批下载失败会记录到 _archive_failed.json，不中断其余条目；失败条目保留外链与现有备用兜底。
- 下载后用 PIL 校验可打开且短边不小于 80px，统一转 JPEG 归档。
"""
import re, json, pathlib, sys, hashlib, urllib.request, urllib.parse, io, time, collections
from concurrent.futures import ThreadPoolExecutor, as_completed
from PIL import Image

ROOT = pathlib.Path(__file__).resolve().parent.parent
HTML = ROOT / "次元坐标-中国动漫巡礼地图-全量双图版.html"
REPO = ROOT / "github-repo"
ASSETS = REPO / "assets" / "img"
MAPFILE = REPO / "assets" / "map.json"
FAILED = ROOT / "_archive_failed.json"
EXACT = {"同机位", "同建筑", "同街区", "原型", "官方对照"}
CDN_KEEP = {"aka.doubaocdn.com", "media.doubao.com", "p3-doubao-search-sign.byteimg.com",
            "p26-doubao-search-sign.byteimg.com", "p11-doubao-search-sign.byteimg.com"}
UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0 Safari/537.36"


def collect(works, verified_only):
    queue, meta, seen = [], {}, set()
    for w in works:
        for s in w["spots"]:
            if verified_only and (s.get("story") or s.get("imageMatch") not in EXACT):
                continue
            for field in ("still", "real", "stillBackup"):
                u = s.get(field)
                if not u or not str(u).startswith("http"):
                    continue
                if urllib.parse.urlparse(u).netloc in CDN_KEEP or u in seen:
                    continue
                seen.add(u)
                meta[u] = dict(work=w["title"], spot=s["name"], field=field)
                queue.append(u)
    return queue, meta


def fetch(u, retries=2):
    h = hashlib.md5(u.encode()).hexdigest()[:12]
    dst = ASSETS / (h + ".jpg")
    if dst.exists() and dst.stat().st_size > 0:
        return u, "exists", "assets/img/" + dst.name, ""
    last = ""
    for attempt in range(retries + 1):
        try:
            req = urllib.request.Request(u, headers={"User-Agent": UA, "Referer": "https://66shun66.github.io/"})
            data = urllib.request.urlopen(req, timeout=20).read()
            im = Image.open(io.BytesIO(data)); im.load()
            if min(im.size) < 80:
                return u, "tiny", "", f"{im.size[0]}x{im.size[1]}"
            im = im.convert("RGB"); im.thumbnail((1600, 1600))
            im.save(dst, "JPEG", quality=88)
            return u, "ok", "assets/img/" + dst.name, f"{im.size[0]}x{im.size[1]}"
        except Exception as e:
            last = f"{type(e).__name__}: {e}"
            time.sleep(1)
    return u, "fail", "", last


def main():
    apply = "--apply" in sys.argv
    replace = "--replace" in sys.argv
    verified_only = "--verified-only" in sys.argv
    html = HTML.read_text(encoding="utf-8")
    works = json.loads(re.search(r"const WORKS = (\[.*?\]);\s*\nconst PAIRS", html, re.S).group(1))
    queue, meta = collect(works, verified_only)

    print(f"待归档 {len(queue)} 张外链图（verified_only={verified_only}, apply={apply}, replace={replace}）")
    if not apply:
        dom = collections.Counter(urllib.parse.urlparse(q).netloc for q in queue)
        for d, n in dom.most_common():
            print(" ", n, d)
        print("dry-run：加 --apply 执行下载。")
        return

    ASSETS.mkdir(parents=True, exist_ok=True)
    mapping, failed, stats = {}, [], collections.Counter()
    with ThreadPoolExecutor(max_workers=8) as ex:
        futs = {ex.submit(fetch, u): u for u in queue}
        done = 0
        for fut in as_completed(futs):
            u, st, local, info = fut.result()
            stats[st] += 1; done += 1
            if st in ("ok", "exists"):
                mapping[u] = local
            else:
                rec = dict(meta[u]); rec["status"] = st; rec["error"] = info; rec["url"] = u
                failed.append(rec)
            if done % 50 == 0:
                print(f"  ... {done}/{len(queue)} {dict(stats)}")

    MAPFILE.parent.mkdir(parents=True, exist_ok=True)
    MAPFILE.write_text(json.dumps(mapping, ensure_ascii=False, indent=1), encoding="utf-8")
    FAILED.write_text(json.dumps(failed, ensure_ascii=False, indent=1), encoding="utf-8")

    if replace and mapping:
        n = 0
        for u, local in mapping.items():
            a, b = json.dumps(u, ensure_ascii=False), json.dumps(local, ensure_ascii=False)
            if a in html:
                html = html.replace(a, b); n += 1
        HTML.write_text(html, encoding="utf-8")
        print(f"✓ 已回写 HTML {n} 条外链 → 本地")

    print(f"✓ 归档 {len(mapping)} 张，失败 {len(failed)}；映射 {MAPFILE.relative_to(REPO)}")


if __name__ == "__main__":
    main()
