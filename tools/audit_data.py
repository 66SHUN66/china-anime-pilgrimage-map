#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
数据质量静态巡检：不联网，解析主 HTML 内联 WORKS，输出可维护性报表。

覆盖项：
- 作品年份缺失（year=0 / 空）
- 剧照 / 实景空缺
- 重复坐标（撞车）
- 同名点位（跨作品 / 双轨）
- 对照口径分布
- 外链图片域名分布（去本地归档的依赖面）

用法：
    python tools/audit_data.py            # 打印汇总 + 明细清单
    python tools/audit_data.py --json     # 额外写 _audit_data.json
"""
import re, json, pathlib, sys, urllib.parse, collections

ROOT = pathlib.Path(__file__).resolve().parent.parent
HTML = next((p for p in [ROOT / "次元坐标-中国动漫巡礼地图-全量双图版.html", ROOT / "index.html"] if p.exists()), ROOT / "index.html")
EXACT = {"同机位", "同建筑", "同街区", "原型", "官方对照"}


def load():
    html = HTML.read_text(encoding="utf-8")
    works = json.loads(re.search(r"const WORKS = (\[.*?\]);\s*\nconst PAIRS", html, re.S).group(1))
    return works


def main():
    dump = "--json" in sys.argv
    works = load()
    spots = [s for w in works for s in w["spots"]]

    # 1. 年份缺失
    year0 = [w["title"] for w in works if not w.get("year")]

    # 2. 图片空缺
    still_empty = [{"work": w["title"], "spot": s["name"], "id": s.get("id")}
                   for w in works for s in w["spots"] if not (s.get("still") or "")]
    real_empty = [{"work": w["title"], "spot": s["name"], "id": s.get("id")}
                  for w in works for s in w["spots"] if not (s.get("real") or "")]

    # 3. 重复坐标
    coord = collections.defaultdict(list)
    for s in spots:
        if s.get("lat") and s.get("lng"):
            coord[(round(s["lat"], 4), round(s["lng"], 4))].append(s["name"])
    clashes = [{"coord": list(k), "names": v, "count": len(v)} for k, v in coord.items() if len(v) > 1]

    # 4. 同名点位
    name_cnt = collections.defaultdict(list)
    for w in works:
        for s in w["spots"]:
            name_cnt[s["name"]].append(w["title"])
    dup_names = [{"name": n, "works": v, "count": len(v)} for n, v in name_cnt.items() if len(v) > 1]

    # 5. 口径分布
    match_dist = collections.Counter((s.get("imageMatch") or "未标") for s in spots)

    # 6. 外链域名分布
    def dom(u):
        return urllib.parse.urlparse(u).netloc if u else "-"
    ext = collections.Counter()
    for s in spots:
        for k in ("still", "stillBackup", "real"):
            u = s.get(k) or ""
            if u.startswith("http"):
                ext[f"{k}:{dom(u)}"] += 1

    report = {
        "summary": {
            "works": len(works), "spots": len(spots),
            "year_missing": len(year0),
            "still_empty": len(still_empty), "real_empty": len(real_empty),
            "coord_clash_groups": len(clashes),
            "dup_name_groups": len(dup_names),
        },
        "match_dist": dict(match_dist),
        "ext_domains": dict(ext),
        "year_missing": year0,
        "still_empty": still_empty,
        "real_empty": real_empty,
        "coord_clashes": clashes,
        "dup_names": dup_names,
    }

    print("=== 数据质量巡检 ===")
    for k, v in report["summary"].items():
        print(f"  {k}: {v}")
    print("\n口径分布:", dict(match_dist))
    print("\n外链域名分布:")
    for k, v in ext.most_common():
        print(f"  {v:4d}  {k}")
    print(f"\n年份缺失明细 ({len(year0)}):", "、".join(year0[:20]) + (" …" if len(year0) > 20 else ""))

    if dump:
        out = ROOT / "_audit_data.json"
        out.write_text(json.dumps(report, ensure_ascii=False, indent=1), encoding="utf-8")
        print(f"\n✓ 明细已写入 {out.name}")


if __name__ == "__main__":
    main()
