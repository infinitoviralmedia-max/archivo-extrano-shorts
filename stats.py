"""Estadísticas de los shorts publicados (YouTube, Instagram, Facebook). Solo lectura."""
import json
import re

import requests

from pipeline import config
from pipeline.publish import meta

G = meta.G
UA = {"User-Agent": "Mozilla/5.0", "Accept-Language": "es"}


def yt_views(vid: str):
    try:
        html = requests.get(f"https://www.youtube.com/shorts/{vid}", headers=UA, timeout=30).text
        m = re.search(r'"viewCount":"(\d+)"', html) or re.search(r'"viewCount":\{"simpleText":"([\d.,]+)', html)
        likes = re.search(r'"likeCount":"?(\d+)', html)
        return (int(re.sub(r"\D", "", m.group(1))) if m else None, int(likes.group(1)) if likes else None)
    except Exception:
        return (None, None)


def ig_stats(mid: str, tok: str):
    d = requests.get(f"{G}/{mid}", params={"fields": "like_count,comments_count", "access_token": tok}, timeout=30).json()
    views = None
    for metric in ("views", "plays", "ig_reels_aggregated_all_plays_count"):
        r = requests.get(f"{G}/{mid}/insights", params={"metric": metric, "access_token": tok}, timeout=30).json()
        if "data" in r and r["data"]:
            views = r["data"][0]["values"][0]["value"]
            break
    return views, d.get("like_count"), d.get("comments_count")


def fb_stats(vid: str, tok: str):
    views = None
    r = requests.get(f"{G}/{vid}/video_insights", params={"access_token": tok}, timeout=30).json()
    for it in r.get("data", []):
        if it.get("name") in ("blue_reels_play_count", "fb_reels_total_plays", "total_video_views"):
            views = it["values"][0]["value"]
            break
    d = requests.get(f"{G}/{vid}", params={"fields": "likes.summary(true),comments.summary(true)", "access_token": tok},
                     timeout=30).json()
    likes = d.get("likes", {}).get("summary", {}).get("total_count")
    return views, likes, r.get("error", {}).get("message") if views is None else None


def main():
    hist = json.loads((config.ROOT / "history.json").read_text(encoding="utf-8"))
    page_tok = meta._page_token()
    user_tok = config.META_PAGE_TOKEN if meta._IS_USER_TOKEN else page_tok
    rows = []
    for x in hist:
        p = x.get("published", {})
        yt = p.get("yt", "")
        if not str(yt).startswith("http"):
            continue
        row = {"fecha": x["date"], "titulo": x["title"][:55]}
        row["yt_views"], row["yt_likes"] = yt_views(yt.rsplit("/", 1)[-1])
        if str(p.get("ig", "")).startswith("instagram media id"):
            row["ig_views"], row["ig_likes"], row["ig_coment"] = ig_stats(p["ig"].split()[-1], user_tok)
        if str(p.get("fb", "")).startswith("facebook reel"):
            row["fb_views"], row["fb_likes"], err = fb_stats(p["fb"].split()[-1], page_tok)
            if err:
                row["fb_err"] = err[:80]
        rows.append(row)
        print("STATS", json.dumps(row, ensure_ascii=False))


if __name__ == "__main__":
    main()
