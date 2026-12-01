from decimal import Decimal, InvalidOperation, ROUND_CEILING
import json
import os
import re
from urllib.error import URLError
from urllib.parse import urlsplit
from urllib.request import Request, HTTPRedirectHandler, ProxyHandler, build_opener

from . import budget
from .db import RuleError, decode, encode
from .jobs import checkpoint


SCRIPT_SCHEMA = {
    "type": "object",
    "additionalProperties": False,
    "required": ["scenes"],
    "properties": {"scenes": {
        "type": "array", "minItems": 2, "maxItems": 5,
        "items": {
            "type": "object", "required": ["title", "script", "visual_query", "claims"],
            "additionalProperties": False,
            "properties": {
                "title": {"type": "string", "minLength": 1, "maxLength": 80},
                "script": {"type": "string", "minLength": 4, "maxLength": 340},
                "visual_query": {"type": "string", "maxLength": 120},
                "claims": {"type": "array", "maxItems": 3, "items": {
                    "type": "object", "required": ["claim"],
                    "additionalProperties": False,
                    "properties": {"claim": {"type": "string", "minLength": 1, "maxLength": 350},
                                   "url": {"type": ["string", "null"], "maxLength": 1000},
                                   "excerpt": {"type": ["string", "null"], "maxLength": 320}},
                }},
            },
        },
    }},
}


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def request_json(url, *, payload=None, headers=None, timeout=30):
    headers = {"Accept": "application/json", **(headers or {})}
    body = None
    if payload is not None:
        body = json.dumps(payload).encode("utf-8")
        headers["Content-Type"] = "application/json"
    request = Request(url, body, headers)
    handlers = [NoRedirect()]
    if urlsplit(url).hostname in {"127.0.0.1", "localhost", "::1"}:
        handlers.append(ProxyHandler({}))
    with build_opener(*handlers).open(request, timeout=timeout) as response:
        return json.loads(response.read(4_000_000))


def generate(store, job, prompt, *, provider=None, model=None):
    provider = provider or store.config.provider
    model = model or os.environ.get("AGENCY_MODEL", "qwen2.5:1.5b" if provider == "ollama" else "")
    if not re.fullmatch(r"[\w.:-]{1,100}", model) or "cloud" in model.casefold():
        raise RuleError("Configure AGENCY_MODEL with a supported model name")
    if provider == "ollama":
        with store.connection() as db:
            checkpoint(db, job)
        try:
            result = request_json("http://127.0.0.1:11434/api/generate", payload={
                "model": model, "prompt": prompt, "stream": False, "format": SCRIPT_SCHEMA,
                "options": {"num_ctx": 8192, "num_predict": 2300, "temperature": 0.3},
            }, timeout=85)
            parsed = json.loads(result["response"])
            encode(parsed)
            return parsed, {
                "provider": provider, "model": model, "input_tokens": result.get("prompt_eval_count"),
                "output_tokens": result.get("eval_count"),
            }
        except (URLError, TimeoutError, ValueError, KeyError) as exc:
            raise RuleError("Ollama generation failed. Check the installed local model and response.") from exc
    if provider != "claude" or not store.config.paid_enabled:
        raise RuleError("Paid inference requires AGENCY_ALLOW_PAID=yes")
    key = os.environ.get("ANTHROPIC_API_KEY")
    if not key:
        raise RuleError("Set ANTHROPIC_API_KEY to use Claude")
    try:
        rates = tuple(Decimal(os.environ.get("AGENCY_CLAUDE_" + direction + "_USD_PER_MTOK", "0"))
                      for direction in ("INPUT", "OUTPUT"))
        if not all(rate.is_finite() and 0 < rate <= 10_000 for rate in rates):
            raise InvalidOperation
    except InvalidOperation as exc:
        raise RuleError("Set positive Claude input and output prices for the configured model") from exc
    if len(prompt.encode()) > 12_000:
        raise RuleError("Claude prompt is too long for the configured budget calculation")

    def cost(input_tokens, output_tokens):
        return int((rates[0] * input_tokens + rates[1] * output_tokens).to_integral_value(rounding=ROUND_CEILING))

    operation = f"claude:{job.id}"
    with store.tx() as db:
        checkpoint(db, job)
        cached = db.execute("SELECT data,usage FROM provider_outputs WHERE job_id=?", (job.id,)).fetchone()
        if cached:
            return decode(cached["data"]), decode(cached["usage"])
        budget.reserve(db, operation=operation, estimate=cost(len(prompt.encode()) + 2048, 1000),
                       category="Claude script", timezone=store.config.timezone)
    try:
        result = request_json("https://api.anthropic.com/v1/messages", payload={
            "model": model, "max_tokens": 1000, "messages": [{"role": "user", "content": prompt}],
        }, headers={"x-api-key": key, "anthropic-version": "2023-06-01"}, timeout=60)
        usage = result["usage"]
        actual = cost(usage["input_tokens"], usage["output_tokens"])
    except (URLError, TimeoutError, ValueError, KeyError, TypeError) as exc:
        with store.tx() as db:
            budget.settle(db, operation, None, {"provider": provider, "model": model})
        raise RuleError("Claude spend is uncertain. Check provider usage before requesting another operation.") from exc
    usage = {"provider": provider, "model": model, **usage}
    try:
        content = "".join(block["text"] for block in result["content"] if block["type"] == "text")
        parsed = json.loads(content)
        serialized = encode(parsed)
    except (ValueError, KeyError, TypeError) as exc:
        with store.tx() as db:
            budget.settle(db, operation, actual, usage)
        raise RuleError("Claude returned an unusable script. Usage was recorded.") from exc
    with store.tx() as db:
        budget.settle(db, operation, actual, usage)
        db.execute("INSERT INTO provider_outputs VALUES (?,?,?)", (job.id, serialized, encode(usage)))
    return parsed, usage
