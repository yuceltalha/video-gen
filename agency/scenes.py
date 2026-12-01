"""Turn script paragraphs into scene assignments without a timeline editor."""
from collections import defaultdict
from hashlib import sha256
import re

from .store import StudioError, text


def script_parts(script):
    paragraphs = re.split(r"\n\s*\n", script.strip())
    chunks = []
    for paragraph in paragraphs:
        sentences = re.split(r"(?<=[.!?])\s+", paragraph.strip())
        current = []
        for sentence in sentences:
            if current and sum(len(item.split()) for item in current) + len(sentence.split()) > 55:
                chunks.append(" ".join(current))
                current = []
            if sentence:
                current.append(sentence)
        if current:
            chunks.append(" ".join(current))
    if len(chunks) > 50:
        raise StudioError("Bir videoda en çok 50 sahne kullanılabilir.")
    return chunks


def build_scenes(item):
    source = item["source"]
    original = defaultdict(list)
    ordered_parts = []
    for scene in source.get("scenes", []):
        for index, part in enumerate(script_parts(scene["script"])):
            ordered_parts.append(part)
            original[" ".join(part.split())].append(scene if index == 0 else {
                "title": scene.get("title"), "asset_search_terms": scene.get("asset_search_terms")})
    narration = item["script"]
    parts = ordered_parts if ordered_parts and " ".join(narration.split()) == " ".join(
        " ".join(ordered_parts).split()) else script_parts(narration)
    if len(parts) > 50:
        raise StudioError("Bir videoda en çok 50 sahne kullanılabilir.")
    seen = defaultdict(int)
    scenes = []
    for number, script in enumerate(parts, 1):
        normalized = " ".join(script.split())
        seen[normalized] += 1
        key = sha256(normalized.encode()).hexdigest()[:24] + "-" + str(seen[normalized])
        matching = original[normalized]
        meta = matching[seen[normalized]-1] if seen[normalized] <= len(matching) else {}
        patch = source.get("studio_scene_overrides", {}).get(key, {})
        scenes.append({"key": key, "script": script,
                       "title": meta.get("title") or f"Sahne {number}",
                       "query": patch.get("query", meta.get("asset_search_terms")) or "",
                       "media_id": patch.get("media_id", meta.get("media_id"))})
    return scenes


def scene_overrides(form, item):
    previous = item["source"].get("studio_scene_overrides", {})
    result = {}
    for scene in build_scenes(item):
        key = scene["key"]
        media_field, query_field = f"media_{key}", f"query_{key}"
        if media_field not in form and query_field not in form:
            if key in previous:
                result[key] = previous[key]
            continue
        asset = form.get(media_field, str(scene["media_id"] or ""))
        if asset and (not asset.isascii() or not asset.isdecimal() or len(asset) > 12):
            raise StudioError("Sahne için kütüphaneden bir medya seç.")
        query = text(form.get(query_field, scene["query"]), "Stok araması", 180, optional=True)
        result[key] = {"media_id": int(asset) if asset else None, "query": query}
    return result


def search_queries(scene, title):
    # Explicit tags win. Otherwise use a short literal phrase from the scene and the topic.
    if scene["query"]:
        return [scene["query"]]
    words = re.findall(r"[^\W\d_]+", scene["script"])
    phrase = [word for word in words if len(word) >= 4][:5]
    return list(dict.fromkeys(filter(None, [" ".join(phrase), title])))
