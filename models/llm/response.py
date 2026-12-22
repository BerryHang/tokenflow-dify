"""Decode JSON and SSE. Only emit complete, uniquely identified tool calls."""

import json
from collections.abc import Iterable, Iterator
from dataclasses import dataclass, field

from dify_plugin.entities.model.message import AssistantPromptMessage
from dify_plugin.errors.model import InvokeRateLimitError, InvokeServerUnavailableError

from gateway import INVALID_RESPONSE


def events(lines: Iterable[str]) -> Iterator[dict]:
    # SSE allows comments and multiple data lines in a single event.
    data = []
    for line in lines:
        if line.startswith("data:"):
            data.append(line[5:].lstrip(" "))
        elif not line and data:
            value = "\n".join(data)
            data.clear()
            if value == "[DONE]":
                return
            yield json.loads(value)
    if data and data != ["[DONE]"]:
        yield json.loads("\n".join(data))


def check_error(data: dict) -> None:
    if data.get("error") or data.get("type") == "error":
        if (data.get("error") or {}).get("type") == "rate_limit_error":
            raise InvokeRateLimitError("TokenFlow rate limit reached. Please retry later.")
        raise InvokeServerUnavailableError("TokenFlow reported an error during generation.")


@dataclass
class Tool:
    id: str = ""
    name: str = ""
    arguments: str = ""

    def complete(self) -> AssistantPromptMessage.ToolCall:
        arguments = self.arguments or "{}"
        if not self.id or not self.name or not isinstance(json.loads(arguments), dict):
            raise InvokeServerUnavailableError("TokenFlow returned an incomplete tool call.")
        return AssistantPromptMessage.ToolCall(
            id=self.id,
            type="function",
            function={"name": self.name, "arguments": arguments},
        )


@dataclass
class Reply:
    usage: dict = field(default_factory=dict)
    calls: dict[int, Tool] = field(default_factory=dict)
    finish: str | None = None
    stopped: bool = False

    def openai(self, data: dict, stream: bool) -> str:
        check_error(data)
        self.usage.update(data.get("usage") or {})
        if not data["choices"] and stream:
            return ""
        choice = data["choices"][0]
        message = choice["delta" if stream else "message"] or {}
        for pos, part in enumerate(message.get("tool_calls") or []):
            tool = self.calls.setdefault(part.get("index", pos), Tool())
            tool.id += part.get("id") or ""
            function = part.get("function") or {}
            tool.name += function.get("name") or ""
            tool.arguments += function.get("arguments") or ""
        if choice.get("finish_reason"):
            self.finish = choice["finish_reason"]
            self.stopped = True
        return message.get("content") or ""

    def _block(self, block: dict, index: int) -> str:
        if block["type"] == "tool_use":
            args = json.dumps(block["input"], ensure_ascii=False) if block.get("input") else ""
            self.calls[index] = Tool(block["id"], block["name"], args)
        return block["text"] if block["type"] == "text" else ""

    def anthropic(self, data: dict, stream: bool) -> str:
        check_error(data)
        if not stream:
            self.usage.update(data.get("usage") or {})
            return "".join(self._block(block, i) for i, block in enumerate(data["content"]))
        match data["type"]:
            case "message_start":
                self.usage.update(data["message"].get("usage") or {})
            case "content_block_start":
                return self._block(data["content_block"], data["index"])
            case "content_block_delta":
                delta = data["delta"]
                if delta["type"] == "text_delta":
                    return delta["text"]
                if delta["type"] == "input_json_delta":
                    self.calls[data["index"]].arguments += delta["partial_json"]
            case "message_delta":
                self.usage.update(data.get("usage") or {})
                reason = data["delta"].get("stop_reason")
                if reason:
                    self.finish = {"max_tokens": "length", "tool_use": "tool_calls"}.get(reason, "stop")
            case "message_stop":
                self.stopped = True
        return ""

    def tools(self) -> list[AssistantPromptMessage.ToolCall]:
        calls = [self.calls[index].complete() for index in sorted(self.calls)]
        if len({call.id for call in calls}) != len(calls):
            raise InvokeServerUnavailableError(INVALID_RESPONSE)
        return calls

    def token_counts(self) -> tuple[int | None, int | None]:
        usage = self.usage
        prompt = usage.get("prompt_tokens", usage.get("input_tokens"))
        if prompt is not None:
            prompt += usage.get("cache_creation_input_tokens", 0) + usage.get(
                "cache_read_input_tokens", 0
            )
        return prompt, usage.get("completion_tokens", usage.get("output_tokens"))
