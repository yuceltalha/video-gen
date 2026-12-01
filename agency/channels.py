import json
import os
import re
from urllib.error import URLError
from urllib.parse import urlencode, urlsplit
from urllib.request import Request, build_opener

from .db import RuleError
from .providers import NoRedirect, request_json


PLATFORMS = {
    "youtube": "YouTube Shorts",
    "instagram": "Instagram Reels",
    "tiktok": "TikTok",
}


def external_identifier(platform, value):
    regexes = {"youtube": r"[A-Za-z0-9_-]{11}", "instagram": r"\d{5,25}", "tiktok": r"\d{5,25}"}
    if platform not in regexes or not re.fullmatch(regexes[platform], value):
        raise RuleError("Enter the platform's video ID")
    return value


def metadata(platform, title, synthetic, sources=(), *, caption=None, hashtags=()):
    disclosure = "AI-generated narration and production assistance." if synthetic else ""
    credits = []
    for scene in sources:
        visual = scene.get("visual", {})
        if visual.get("provider") == "Pexels":
            credits.append(f'{visual["creator"]} on Pexels · {visual["source"]}')
    description = "\n\n".join(filter(None, (caption or title, disclosure,
                                               " ".join(hashtags), "\n".join(dict.fromkeys(credits)))))
    if platform == "youtube":
        return {"snippet": {"title": title[:100], "description": f"{description}\n#Shorts",
                            "categoryId": "27", "defaultLanguage": "en"},
                "status": {"privacyStatus": "private", "containsSyntheticMedia": synthetic},
                "operator_fields": ["Review audience designation in YouTube Studio before public release."]}
    if platform == "instagram":
        return {"media_type": "REELS", "caption": description,
                "operator_fields": ["Apply Meta's AI label in the composer when required."]}
    if platform == "tiktok":
        return {"post_info": {"title": description, "is_aigc": synthetic},
                "operator_fields": ["Select privacy, interaction settings, and AI disclosure in TikTok's composer."]}
    raise RuleError("Choose a supported platform")


def youtube_private_upload(path, info):
    token = os.environ.get("AGENCY_YOUTUBE_UPLOAD_TOKEN")
    if not token or os.environ.get("AGENCY_ALLOW_YOUTUBE_UPLOAD") != "yes":
        raise RuleError("A configured and explicitly authorized YouTube upload is required")
    opener = build_opener(NoRedirect())
    data = json.dumps({key: info[key] for key in ("snippet", "status")}).encode()
    base = "https://www.googleapis.com/upload/youtube/v3/videos"
    request = Request(base + "?uploadType=resumable&part=snippet,status", data, {
        "Authorization": "Bearer " + token, "Content-Type": "application/json",
        "X-Upload-Content-Type": "video/mp4", "X-Upload-Content-Length": str(path.stat().st_size),
    })
    with opener.open(request, timeout=30) as response:
        location = response.headers.get("Location", "")
    parsed = urlsplit(location)
    if parsed.scheme != "https" or parsed.netloc != "www.googleapis.com" or parsed.path != "/upload/youtube/v3/videos":
        raise RuleError("YouTube returned an unexpected upload location")
    with path.open("rb") as stream:
        req = Request(location, stream, {"Authorization": "Bearer " + token,
                                         "Content-Type": "video/mp4",
                                         "Content-Length": str(path.stat().st_size)}, method="PUT")
        with opener.open(req, timeout=75) as response:
            result = json.loads(response.read(1_000_000))
    return external_identifier("youtube", result["id"])


def configured_metrics(platform):
    tokens = {
        "youtube": "AGENCY_YOUTUBE_READ_TOKEN", "instagram": "AGENCY_INSTAGRAM_READ_TOKEN",
        "tiktok": "AGENCY_TIKTOK_READ_TOKEN",
    }
    return platform in tokens and bool(os.environ.get(tokens[platform]))


def owned_metrics(platform, external_id, published_on, end_day):
    external_identifier(platform, external_id)
    if not configured_metrics(platform):
        raise RuleError("Platform read credentials have not been configured")
    if platform == "youtube":
        token = os.environ["AGENCY_YOUTUBE_READ_TOKEN"]
        headers = {"Authorization": "Bearer " + token}
        params = urlencode({"part": "statistics", "id": external_id})
        result = request_json("https://www.googleapis.com/youtube/v3/videos?" + params, headers=headers)
        items = result.get("items", [])
        if not items:
            raise RuleError("YouTube did not return this video")
        stats = items[0].get("statistics", {})
        values = {"views": stats.get("viewCount"), "engagement": sum(
            int(stats[k]) for k in ("likeCount", "commentCount") if k in stats
        ) if all(k in stats for k in ("likeCount", "commentCount")) else None}
        params = urlencode({"ids": "channel==MINE", "startDate": published_on, "endDate": end_day,
                            "filters": "video==" + external_id,
                            "metrics": "estimatedMinutesWatched,averageViewPercentage,subscribersGained,subscribersLost"})
        try:
            report = request_json("https://youtubeanalytics.googleapis.com/v2/reports?" + params, headers=headers)
            if report.get("rows"):
                minutes, retention, gained, lost = report["rows"][0]
                values.update(watch_seconds=float(minutes) * 60, retention_pct=retention,
                              follower_growth=int(gained) - int(lost))
        except (URLError, TimeoutError, ValueError, TypeError):
            pass
        return values
    if platform == "tiktok":
        headers = {"Authorization": "Bearer " + os.environ["AGENCY_TIKTOK_READ_TOKEN"]}
        fields = "id,view_count,like_count,comment_count,share_count"
        result = request_json("https://open.tiktokapis.com/v2/video/query/?fields=" + fields,
                              payload={"filters": {"video_ids": [external_id]}}, headers=headers)
        videos = result.get("data", {}).get("videos", [])
        if not videos:
            raise RuleError("TikTok Display API did not return this owned video")
        item = videos[0]
        keys = ("like_count", "comment_count", "share_count")
        return {"views": item.get("view_count"),
                "engagement": sum(int(item[k]) for k in keys) if all(k in item for k in keys) else None}
    version = os.environ.get("AGENCY_META_GRAPH_VERSION", "")
    if not re.fullmatch(r"v\d{2}\.0", version):
        raise RuleError("Configure AGENCY_META_GRAPH_VERSION with your enabled Graph API version")
    headers = {"Authorization": "Bearer " + os.environ["AGENCY_INSTAGRAM_READ_TOKEN"]}
    values = {}
    metrics = {"views": "views", "reach": "reach", "total_interactions": "engagement",
               "ig_reels_video_view_total_time": "watch_seconds"}
    for name, field in metrics.items():
        endpoint = f"https://graph.instagram.com/{version}/{external_id}/insights?metric={name}"
        try:
            response = request_json(endpoint, headers=headers)
        except (URLError, TimeoutError):
            continue
        data = response.get("data", [])
        if data and data[0].get("values"):
            value = data[0]["values"][0].get("value")
            values[field] = value / 1000 if field == "watch_seconds" and value is not None else value
    if not values:
        raise RuleError("Instagram did not return supported insights for this video")
    return values
