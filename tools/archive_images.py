#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
图片归档骨架：把已核点位的外链图片下载到仓库 assets/img/，降低对百度 / anitabi
等第三方图床的长期依赖。默认 dry-run 只列清单；加 --apply 才真正下载并写映射。

用法：
    python tools/archive_images.py              # 列出待归档图片（不下载）
    python tools/archive_images.py --apply      # 下载到 github-repo/assets/img/
    python tools/archive_images.py --apply --verified-only

说明：
- 文件名取 URL 哈希，避免重名；映射写 assets/map.json（外链 -> 本地相对路径）。
- 已在 aka.doubaocdn.com 等稳定 CDN 的图片不重复归档。
- 单批下载失败会记录到 _archive_failed.json，不中断其余条目。
"""
import re, json, pathlib, sys, hashlib, urllib.request, urllib.error, mimetypes, collections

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


def ext_for(ctype, url):
    if ctype:
        if "jpeg" in ctype or "jpg" in ctype: return ".jpg"
        if "png" in ctype: return ".png"
        if "webp" in ctype: return ".webp"
        if "gif" in ctype: return ".gif"
    return pathlib.Path(urllib.request.urlparse(url).path).suffix or ".jpg"


def main():
    apply = "--apply" in sys.argv
    verified_only = "--verified-only" in sys.argv
    html = HTML.read_text(encoding="utf-8")
    works = json.loads(re.search(r"const WORKS = (\[.*?\]);\s*\nconst PAIRS", html, re.S).group(1))

    queue, seen = [], set()
    for w in works:
        for s in w["spots"]:
            if verified_only and (s.get("story") or s.get("imageMatch") not in EXACT):
                continue
            for field in ("still", "real", "stillBackup"):
                u = s.get(field)
                if not u or not u.startswith("http"): continue
                if urllib.request.urlparse(u).netloc in CDN_KEEP: continue
                if u in seen: continue
                seen.add(u)
                queue.append(dict(url=u, work=w["title"], spot=s["name"], field=field))

    print(f"待归档 {len(queue)} 张外链图（verified_only={verified_only}, apply={apply}）")
    if not apply:
        dom = collections.Counter(urllib.request.urlparse(q["url"]).netloc for q in queue)
        for d, n in dom.most_common(): print(" ", n, d)
        print("dry-run：加 --apply 执行下载。")
        return

    ASSETS.mkdir(parents=True, exist_ok=True)
    mapping, failed = {}, []
    for i, q in enumerate(queue, 1):
        h = hashlib.md5(q["url"].encode()).hexdigest()[:12]
        try:
            req = urllib.request.Request(q["url"], headers={"User-Agent": UA, "Referer": "https://66shun66.github.io/"})
            with urllib.request.urlopen(req, timeout=20) as r:
                data = r.read()
                ext = ext_for(r.headers.get("Content-Type", ""), q["url"])
                fname = h + ext
                (ASSETS / fname).write_bytes(data)
                mapping[q["url"]] = "assets/img/" + fname
            if i % 25 == 0: print(f"  ... {i}/{len(queue)}")
        except Exception as e:
            q["error"] = f"{type(e).__name__}: {e}"
            failed.append(q)

    MAPFILE.write_text(json.dumps(mapping, ensure_ascii=False, indent=1), encoding="utf-8")
    FAILED.write_text(json.dumps(failed, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"✓ 归档 {len(mapping)} 张，失败 {len(failed)}；映射 {MAPFILE.relative_to(REPO)}")


if __name__ == "__main__":
    main()
