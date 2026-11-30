import json
import logging
import time
import urllib.error
import urllib.request
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable

log = logging.getLogger("docs_sync.llm")

RETRY_STATUSES = {408, 409, 429, 500, 502, 503, 504}
TOOL_RESULT_LIMIT = 12_000


class LLMError(RuntimeError):
  pass


def completions_url(endpoint: str) -> str:
  endpoint = endpoint.rstrip("/")
  if endpoint.endswith("/chat/completions"):
    return endpoint
  return endpoint + "/chat/completions"


@dataclass
class LLMClient:
  endpoint: str
  api_key: str
  model: str
  timeout: float = 120.0
  attempts: int = 3
  backoff: float = 5.0
  opener: Callable = urllib.request.urlopen
  sleep: Callable[[float], None] = time.sleep

  def chat(self, messages: list[dict], tools: list[dict]) -> tuple[dict, dict]:
    body = {"model": self.model, "messages": messages}
    if tools:
      body["tools"] = tools
      body["tool_choice"] = "auto"
    payload = json.dumps(body).encode()
    request = urllib.request.Request(
      completions_url(self.endpoint),
      data=payload,
      headers={"Content-Type": "application/json", "Authorization": f"Bearer {self.api_key}"},
      method="POST",
    )
    last_error: Exception | None = None
    for attempt in range(1, self.attempts + 1):
      started = time.monotonic()
      try:
        with self.opener(request, timeout=self.timeout) as response:
          data = json.loads(response.read().decode())
        usage = data.get("usage") or {}
        log.info("chat model=%s attempt=%d duration=%.1fs prompt_tokens=%s completion_tokens=%s",
                 self.model, attempt, time.monotonic() - started,
                 usage.get("prompt_tokens"), usage.get("completion_tokens"))
        choices = data.get("choices") or []
        if not choices or "message" not in choices[0]:
          raise LLMError(f"response has no choices: {str(data)[:500]}")
        return choices[0]["message"], usage
      except urllib.error.HTTPError as err:
        detail = err.read().decode(errors="replace")[:500]
        last_error = LLMError(f"HTTP {err.code} from {self.endpoint}: {detail}")
        if err.code not in RETRY_STATUSES:
          raise last_error from err
      except (urllib.error.URLError, TimeoutError, ConnectionError) as err:
        last_error = LLMError(f"request to {self.endpoint} failed: {err}")
      log.warning("chat attempt %d/%d failed: %s", attempt, self.attempts, last_error)
      if attempt < self.attempts:
        self.sleep(self.backoff * attempt)
    raise last_error or LLMError("chat failed")


@dataclass
class AgentResult:
  summary: str
  steps: int
  tokens: int
  messages: list[dict] = field(default_factory=list)
  capped: bool = False


def truncate(text: str, limit: int = TOOL_RESULT_LIMIT) -> str:
  if len(text) <= limit:
    return text
  return text[:limit] + f"\n[truncated {len(text) - limit} characters, narrow the request]"


KEEP_TOOL_RESULTS = 10
ELIDED_PREFIX = 300
WRAP_UP = ("You have used most of your budget for this run. Stop investigating. Make the edits you already have evidence "
           "for, record add_note(kind=needs_human) for anything unconfirmed, then call finish.")
FINISH_NOW = "Budget exhausted. Call finish now with a summary of what you changed."


def compact(messages: list[dict], keep: int = KEEP_TOOL_RESULTS) -> list[dict]:
  tool_positions = [i for i, m in enumerate(messages) if m["role"] == "tool"]
  stale = set(tool_positions[:-keep]) if keep else set(tool_positions)
  view = []
  for i, message in enumerate(messages):
    if i in stale and len(message["content"]) > ELIDED_PREFIX:
      message = {**message, "content": message["content"][:ELIDED_PREFIX] + "\n[older tool output elided; call the tool again if you need it]"}
    view.append(message)
  return view


def run_agent(client: LLMClient, system: str, user: str, toolbox, max_steps: int = 80,
              token_budget: int = 4_000_000, transcript: Path | None = None, wrap_up: str = WRAP_UP) -> AgentResult:
  messages: list[dict] = [{"role": "system", "content": system}, {"role": "user", "content": user}]
  specs = toolbox.specs()
  tokens = 0
  idle_replies = 0
  nudged = finish_forced = False
  try:
    for step in range(1, max_steps + 1):
      message, usage = client.chat(compact(messages), specs)
      tokens += int(usage.get("total_tokens") or 0)
      tool_calls = message.get("tool_calls") or []
      assistant = {"role": "assistant", "content": message.get("content") or ""}
      if tool_calls:
        assistant["tool_calls"] = tool_calls
      messages.append(assistant)
      if not tool_calls:
        idle_replies += 1
        if idle_replies >= 2:
          raise LLMError("model returned no tool calls twice in a row; the endpoint and model must support tool calling")
        messages.append({"role": "user", "content": "Use the tools to do the work, and call finish when you are done."})
        continue
      idle_replies = 0
      for call in tool_calls:
        function = call.get("function") or {}
        name = function.get("name", "")
        try:
          args = json.loads(function.get("arguments") or "{}")
          if not isinstance(args, dict):
            raise ValueError("arguments must be a JSON object")
          result = toolbox.call(name, args)
        except (ValueError, TypeError) as err:
          result = f"error: {err}"
        messages.append({"role": "tool", "tool_call_id": call.get("id", ""), "content": truncate(str(result))})
      if toolbox.finished is not None:
        return AgentResult(toolbox.finished, step, tokens, messages)
      if tokens > token_budget * 1.25:
        log.warning("token budget %d exceeded after %d steps; keeping the work so far", token_budget, step)
        return AgentResult(f"stopped at the token budget after {step} steps", step, tokens, messages, capped=True)
      if not finish_forced and (step >= max_steps - 2 or tokens > token_budget):
        messages.append({"role": "user", "content": FINISH_NOW})
        finish_forced = nudged = True
      elif not nudged and (step >= int(max_steps * 0.6) or tokens > token_budget * 0.6):
        messages.append({"role": "user", "content": wrap_up})
        nudged = True
    log.warning("no finish after %d steps; keeping the work so far", max_steps)
    return AgentResult(f"stopped at the {max_steps}-step cap", max_steps, tokens, messages, capped=True)
  finally:
    if transcript is not None:
      transcript.parent.mkdir(parents=True, exist_ok=True)
      transcript.write_text(json.dumps(messages, indent=1))
