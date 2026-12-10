"""Shared bits of the LLM steps: an OpenAI-compatible chat client and reply parsing.

Model endpoint (any OpenAI-compatible chat API — vLLM/LiteLLM on SPARK via the broker, or L40S):
  LLM_BASE_URL  e.g. http://<gateway>/v1   (no default: hosts live in config, not code)
  LLM_MODEL     model name as the gateway lists it
  LLM_API_KEY   optional bearer token
"""

import json
import os
import re
import sys
import time
import urllib.error
import urllib.request
from typing import Callable

Chat = Callable[[list[dict]], str]


def http_chat(base_url: str, model: str, api_key: str = "", timeout: float = 180, retries: int = 3,
              max_tokens: int = 0) -> Chat:
    url = base_url.rstrip("/") + "/chat/completions"

    def chat(messages: list[dict]) -> str:
        req_body = {"model": model, "messages": messages, "temperature": 0}
        if max_tokens:
            req_body["max_tokens"] = max_tokens
        body = json.dumps(req_body).encode()
        headers = {"Content-Type": "application/json"}
        if api_key:
            headers["Authorization"] = f"Bearer {api_key}"
        last = None
        for attempt in range(retries + 1):
            req = urllib.request.Request(url, data=body, headers=headers, method="POST")
            try:
                with urllib.request.urlopen(req, timeout=timeout) as resp:
                    return json.load(resp)["choices"][0]["message"]["content"] or ""
            except (urllib.error.URLError, TimeoutError, KeyError) as e:
                last = e
                time.sleep(min(5 * 2**attempt, 60))
        raise RuntimeError(f"chat failed after {retries + 1} attempts: {last}")

    return chat


def chat_from_env(purpose: str, max_tokens: int = 0) -> tuple[Chat, str]:
    """max_tokens: set it for long replies — a gateway default can cut the JSON off."""
    base, model = os.environ.get("LLM_BASE_URL"), os.environ.get("LLM_MODEL")
    if not base or not model:
        sys.exit(f"{purpose}: set LLM_BASE_URL and LLM_MODEL (SPARK via sparkctl, or the L40S window)")
    return http_chat(base, model, os.environ.get("LLM_API_KEY", ""), max_tokens=max_tokens), model


def latex_safe(text: str) -> str:
    """Escape backslashes that are not JSON escapes we expect from a model.

    Models copy LaTeX from abstracts into JSON strings unescaped: "\\log" is invalid JSON,
    and "\\times" or "\\nu" would even parse, silently, as a tab or newline. Only \\\\, \\",
    \\/ and \\uXXXX are kept; every other backslash is taken literally."""
    def fix(m: re.Match) -> str:
        e = m.group(1)
        return m.group(0) if e in ('\\', '"', '/') or len(e) == 5 else "\\\\" + e
    return re.sub(r'\\(\\|"|/|u[0-9a-fA-F]{4}|.)', fix, text, flags=re.S)


def reply_json(text: str) -> dict | None:
    """The last JSON object in a model reply (after any reasoning), or None."""
    text = latex_safe(re.sub(r"<think>.*?</think>", "", text, flags=re.S))
    dec, found, i = json.JSONDecoder(), None, text.find("{")
    while i != -1:
        try:
            obj, end = dec.raw_decode(text, i)
        except json.JSONDecodeError:
            i = text.find("{", i + 1)
            continue
        if isinstance(obj, dict):
            found = obj
        i = text.find("{", end)  # skip the object's own nested braces
    return found


def done_ids(path: str, key: str) -> set:
    """Ids already written to a JSONL output, so a rerun resumes."""
    if not os.path.exists(path):
        return set()
    with open(path) as f:
        return {json.loads(line)[key] for line in f if line.strip()}
