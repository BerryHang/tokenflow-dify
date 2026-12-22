"""Convert Dify messages to TokenFlow's two chat protocols without mutating them."""

import json
from urllib.parse import urlsplit

from dify_plugin.entities.model.message import (
    AssistantPromptMessage,
    ImagePromptMessageContent,
    PromptMessage,
    PromptMessageTool,
    TextPromptMessageContent,
    ToolPromptMessage,
)
from dify_plugin.errors.model import InvokeBadRequestError


def image_block(image: ImagePromptMessageContent, anthropic: bool) -> dict:
    # Pass references to the inference service. Never download a user-supplied URL.
    if image.url:
        url = urlsplit(image.url)
        if url.scheme != "https" or not url.hostname or url.username or url.password:
            raise InvokeBadRequestError("Provide an HTTPS image URL or inline image data.")
        source = {"type": "url", "url": image.url}
    elif image.base64_data and image.mime_type in {"image/jpeg", "image/png", "image/gif", "image/webp"}:
        source = {"type": "base64", "media_type": image.mime_type, "data": image.base64_data}
    else:
        raise InvokeBadRequestError("Expected a JPEG, PNG, GIF or WebP image.")
    if anthropic:
        return {"type": "image", "source": source}
    return {"type": "image_url", "image_url": {"url": image.data}}


def content_blocks(message: PromptMessage, anthropic: bool, vision: bool) -> list[dict]:
    if isinstance(message.content, str):
        return [{"type": "text", "text": message.content}] if message.content else []
    blocks = []
    for part in message.content or []:
        if isinstance(part, TextPromptMessageContent):
            if part.data:
                blocks.append({"type": "text", "text": part.data})
        elif isinstance(part, ImagePromptMessageContent) and vision and message.role.value == "user":
            blocks.append(image_block(part, anthropic))
        else:
            raise InvokeBadRequestError("Use text or enable image input on a vision model.")
    return blocks


def tool_input(arguments: str) -> dict:
    try:
        parsed = json.loads(arguments or "{}")
    except ValueError:
        parsed = None
    if not isinstance(parsed, dict):
        raise InvokeBadRequestError("Tool arguments in the conversation must be a JSON object.")
    return parsed


def build_payload(
    model: str,
    protocol: str,
    messages: list[PromptMessage],
    parameters: dict,
    tools: list[PromptMessageTool] | None,
    stop: list[str] | None,
    stream: bool,
    vision: bool,
) -> dict:
    anthropic = protocol == "anthropic"
    body = {"model": model, "stream": stream, "messages": []}
    for name in ("max_tokens", "temperature", "top_p"):
        if name in parameters:
            body[name] = parameters[name]
    if anthropic:
        body.setdefault("max_tokens", 4096)
        if "temperature" in body and "top_p" in body:
            raise InvokeBadRequestError("Set either temperature or top_p for Anthropic Messages.")
    elif stream:
        body["stream_options"] = {"include_usage": True}

    preference = parameters.get("route_preference", "console")
    if model == "auto" and preference != "console":
        if preference not in ("cost", "balanced", "quality"):
            raise InvokeBadRequestError("Invalid Auto routing preference.")
        body["route"] = {"preference": preference}
    if stop:
        body["stop_sequences" if anthropic else "stop"] = stop
    if tools:
        if anthropic:
            body["tools"] = [
                {"name": t.name, "description": t.description, "input_schema": t.parameters}
                for t in tools
            ]
        else:
            body["tools"] = [{"type": "function", "function": t.model_dump()} for t in tools]

    system = []
    turns = body["messages"]
    for message in messages:
        role = message.role.value
        blocks = content_blocks(message, anthropic, vision)
        text_only = all(block["type"] == "text" for block in blocks)
        text = message.get_text_content()
        if not anthropic:
            turn = {"role": role, "content": text if text_only else blocks}
            if isinstance(message, ToolPromptMessage):
                turn["tool_call_id"] = message.tool_call_id
            if isinstance(message, AssistantPromptMessage) and message.tool_calls:
                turn["tool_calls"] = [call.model_dump() for call in message.tool_calls]
            turns.append(turn)
            continue

        if role in ("system", "developer"):
            system.append(text)
            continue
        if isinstance(message, ToolPromptMessage):
            role = "user"
            blocks = [{"type": "tool_result", "tool_use_id": message.tool_call_id, "content": text}]
        if isinstance(message, AssistantPromptMessage):
            for call in message.tool_calls:
                blocks.append(
                    {
                        "type": "tool_use",
                        "id": call.id,
                        "name": call.function.name,
                        "input": tool_input(call.function.arguments),
                    }
                )
        if not blocks:
            continue
        # Anthropic parallel tool results belong to the same user turn.
        if turns and turns[-1]["role"] == role:
            turns[-1]["content"].extend(blocks)
        else:
            turns.append({"role": role, "content": blocks})
    if system:
        body["system"] = "\n\n".join(system)
    if not turns:
        raise InvokeBadRequestError("Provide at least one conversation message.")
    return body
