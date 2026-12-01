import math
import re
import textwrap


def segments(caption, length, profile, words=()):
    tokens = caption.split()
    if profile["caption"] == "dynamic":
        chunks = [" ".join(tokens[i:i + 5]) for i in range(0, len(tokens), 5)]
    else:
        lines = textwrap.wrap(" ".join(tokens), width=26, break_on_hyphens=False)
        chunks = ["\n".join(lines[i:i + 2]) for i in range(0, len(lines), 2)]
    if not chunks or length / len(chunks) < 0.45:
        return []
    weights = [max(6, len(cue)) for cue in chunks]
    elapsed, total_weight = 0.0, sum(weights)
    boundaries = [0.0]
    for weight in weights[:-1]:
        elapsed += weight
        boundaries.append(length * elapsed / total_weight)
    def normalize(text):
        return re.sub(r"[^a-z0-9]+", "", text.casefold())
    if (words and len(words) == len(tokens) and
            all(normalize(raw[0]) == normalize(token) for raw, token in zip(words, tokens))):
        offset = 0
        aligned = [0.0]
        for chunk in chunks[:-1]:
            offset += len(chunk.split())
            aligned.append(words[offset][1])
        if all(math.isfinite(stamp) for stamp in aligned) and all(
            end - start >= 0.3 for start, end in zip(aligned, aligned[1:] + [length])
        ):
            boundaries = aligned
    return list(zip(boundaries, boundaries[1:] + [length], chunks))
