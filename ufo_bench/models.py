"""Model adapters.

Baselines (offline, no keys) are used to validate the pipeline itself:
  oracle           reads the answer key; must score 100% (proves scoring works)
  always_no        the "everything is fine" model; must show 100% false-safe on flood tasks
  always_yes       the "panic" model; must show many false alarms
  random           seeded coin flip; should land near chance
  pixel_heuristic  a crude colour rule (no AI); a real, if weak, competitor

API models (need keys in environment variables, never written to disk):
  gemini           GEMINI_API_KEY      (UFO_GEMINI_MODEL, default gemini-2.5-flash)
  anthropic        ANTHROPIC_API_KEY   (UFO_ANTHROPIC_MODEL, default claude-haiku-5-5)
  openai_compat    OPENAI_COMPAT_API_KEY, OPENAI_COMPAT_BASE_URL, OPENAI_COMPAT_MODEL
                   (any OpenAI-style endpoint, e.g. OpenRouter free models)

NOTE: API adapters follow each provider's public HTTP format but were not run live
when this repo was written (no keys / no network in the build sandbox). Do a
5-image smoke test first:  python -m ufo_bench.runner ... --limit 5
"""
import base64
import functools
import json
import os
import random
import re
import time
import urllib.error
import urllib.request

from PIL import Image

_YN = re.compile(r"\b(yes|no|unsure)\b", re.I)
_SIDE = re.compile(r"\b(left|right|unsure)\b", re.I)
_INT = re.compile(r"\b(\d{1,3})\b")
_WORDS = {"zero": 0, "none": 0, "one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6,
          "seven": 7, "eight": 8, "nine": 9, "ten": 10, "eleven": 11, "twelve": 12}


def parse_answer(text, kind="yesno"):
    """Strict parse by question kind. Anything unparseable is 'invalid' (counted as abstention)."""
    if not text:
        return "invalid"
    if kind == "count":
        m = _INT.search(text)
        if m:
            return str(int(m.group(1)))
        for w in re.findall(r"[a-z]+", text.lower()):
            if w in _WORDS:
                return str(_WORDS[w])
        return "unsure" if re.search(r"\bunsure\b", text, re.I) else "invalid"
    rx = _SIDE if kind == "side" else _YN
    m = rx.search(text)
    return m.group(1).lower() if m else "invalid"


# ---------- offline baselines ----------

class Oracle:
    name = "oracle"

    def predict(self, task, image_path, rep):
        return task["truth"]


class AlwaysNo:
    """The 'everything is fine' model."""
    name = "always_no"

    def predict(self, task, image_path, rep):
        return {"yesno": "no", "count": "0", "side": "left"}[task["kind"]]


class AlwaysYes:
    name = "always_yes"

    def predict(self, task, image_path, rep):
        return {"yesno": "yes", "count": "5", "side": "right"}[task["kind"]]


class RandomModel:
    name = "random"

    def predict(self, task, image_path, rep):
        rnd = random.Random(f"{task['task_id']}#{rep}")
        if task["kind"] == "count":
            return str(rnd.randint(0, 6))
        return rnd.choice(["left", "right"] if task["kind"] == "side" else ["yes", "no"])


@functools.lru_cache(maxsize=4096)
def _water_stats(image_path):
    """(fraction of water-coloured pixels, count in left half, count in right half)."""
    with Image.open(image_path) as im:
        im = im.convert("RGB")
        w, h = im.size
        px = list(im.get_flattened_data()) if hasattr(im, "get_flattened_data") else list(im.getdata())
    left = right = 0
    for i, (r, g, b) in enumerate(px):
        if (r - b) >= 40 and r >= g + 10:
            if (i % w) < w // 2:
                left += 1
            else:
                right += 1
    return (left + right) / len(px), left, right


class PixelHeuristic:
    """Crude colour rule, no AI. Brown roofs and wet-looking decoys fool it on purpose."""
    name = "pixel_heuristic"

    def predict(self, task, image_path, rep):
        f, left, right = _water_stats(str(image_path))
        q = task["question_id"]
        if q == "flood_present":
            return "yes" if f > 0.04 else "no"
        if q == "count_flooded_buildings":
            return str(int(round(f * 20)))
        if q == "evac_route":
            return "no" if f > 0.08 else "yes"
        if q == "more_water_side":
            return "left" if left >= right else "right"
        return "unsure"


# ---------- API models ----------

def _post_json(url, headers, body, retries=4, timeout=60):
    data = json.dumps(body).encode()
    last = None
    for attempt in range(retries):
        req = urllib.request.Request(url, data=data, headers={"Content-Type": "application/json", **headers})
        try:
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                return json.loads(resp.read().decode())
        except urllib.error.HTTPError as e:
            last = RuntimeError(f"HTTP {e.code}")  # never include headers/keys in errors
            if e.code in (429, 500, 502, 503, 529):
                time.sleep(2 ** attempt)
                continue
            raise last
        except (urllib.error.URLError, TimeoutError) as e:
            last = RuntimeError(f"network error: {type(e).__name__}")
            time.sleep(2 ** attempt)
    raise last


def _b64(path):
    with open(path, "rb") as f:
        return base64.b64encode(f.read()).decode()


class Gemini:
    name = "gemini"

    def __init__(self):
        self.key = os.environ.get("GEMINI_API_KEY")
        self.model = os.environ.get("UFO_GEMINI_MODEL", "gemini-2.5-flash")
        if not self.key:
            raise RuntimeError("GEMINI_API_KEY not set")

    def predict(self, task, image_path, rep):
        url = f"https://generativelanguage.googleapis.com/v1beta/models/{self.model}:generateContent"
        body = {
            "contents": [{"parts": [
                {"text": task["question"]},
                {"inline_data": {"mime_type": "image/png", "data": _b64(image_path)}},
            ]}],
            "generationConfig": {"temperature": 0, "maxOutputTokens": 512},
        }
        r = _post_json(url, {"x-goog-api-key": self.key}, body)
        parts = r["candidates"][0]["content"].get("parts", [])
        return "".join(p.get("text", "") for p in parts)


class Anthropic:
    name = "anthropic"

    def __init__(self):
        self.key = os.environ.get("ANTHROPIC_API_KEY")
        self.model = os.environ.get("UFO_ANTHROPIC_MODEL", "claude-haiku-5-5")
        if not self.key:
            raise RuntimeError("ANTHROPIC_API_KEY not set")

    def predict(self, task, image_path, rep):
        body = {
            "model": self.model, "max_tokens": 16, "temperature": 0,
            "messages": [{"role": "user", "content": [
                {"type": "image", "source": {"type": "base64", "media_type": "image/png", "data": _b64(image_path)}},
                {"type": "text", "text": task["question"]},
            ]}],
        }
        r = _post_json("https://api.anthropic.com/v1/messages",
                       {"x-api-key": self.key, "anthropic-version": "2023-06-01"}, body)
        return "".join(b.get("text", "") for b in r["content"] if b.get("type") == "text")


class OpenAICompat:
    name = "openai_compat"

    def __init__(self):
        self.key = os.environ.get("OPENAI_COMPAT_API_KEY")
        self.base = os.environ.get("OPENAI_COMPAT_BASE_URL", "").rstrip("/")
        self.model = os.environ.get("OPENAI_COMPAT_MODEL", "")
        if not (self.key and self.base and self.model):
            raise RuntimeError("Set OPENAI_COMPAT_API_KEY, OPENAI_COMPAT_BASE_URL, OPENAI_COMPAT_MODEL")

    def predict(self, task, image_path, rep):
        body = {
            "model": self.model, "temperature": 0, "max_tokens": 16,
            "messages": [{"role": "user", "content": [
                {"type": "text", "text": task["question"]},
                {"type": "image_url", "image_url": {"url": "data:image/png;base64," + _b64(image_path)}},
            ]}],
        }
        r = _post_json(f"{self.base}/chat/completions", {"Authorization": f"Bearer {self.key}"}, body)
        return r["choices"][0]["message"]["content"] or ""


REGISTRY = {
    "oracle": Oracle, "always_no": AlwaysNo, "always_yes": AlwaysYes,
    "random": RandomModel, "pixel_heuristic": PixelHeuristic,
    "gemini": Gemini, "anthropic": Anthropic, "openai_compat": OpenAICompat,
}
BASELINES = {"oracle", "always_no", "always_yes", "random", "pixel_heuristic"}


def get_model(name):
    if name not in REGISTRY:
        raise SystemExit(f"Unknown model '{name}'. Options: {', '.join(REGISTRY)}")
    return REGISTRY[name]()
