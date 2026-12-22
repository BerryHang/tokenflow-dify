"""Exercise the actual SDK registry, invocation lifecycle and HTTP encoding offline."""

import json
import unittest
from decimal import Decimal
from unittest.mock import patch

import httpx
from dify_plugin import DifyPluginEnv
from dify_plugin.core.plugin_registration import PluginRegistration
from dify_plugin.entities.model import ModelFeature, ModelPropertyKey, ModelType
from dify_plugin.entities.model.message import (
    ImagePromptMessageContent,
    PromptMessageTool,
    SystemPromptMessage,
    TextPromptMessageContent,
    ToolPromptMessage,
    UserPromptMessage,
)
from dify_plugin.errors.model import (
    CredentialsValidateFailedError,
    InvokeAuthorizationError,
    InvokeBadRequestError,
    InvokeConnectionError,
    InvokeRateLimitError,
    InvokeServerUnavailableError,
)

from gateway import ANTHROPIC, OPENAI

KEY = "offline-example"
CHAT = "deepseek-v4.1-flash"
CLAUDE = "claude-sonnet-5.5"
PROMPT = [SystemPromptMessage(content="Be concise."), UserPromptMessage(content="你好")]
TOOL = PromptMessageTool(name="lookup", description="Look up a city", parameters={"type": "object"})
ANSWER = {
    "choices": [{"message": {"content": "你好"}}],
    "usage": {"prompt_tokens": 8, "completion_tokens": 2},
}


def sse(*events):
    frames = [
        event if isinstance(event, str) else json.dumps(event, ensure_ascii=False) for event in events
    ]
    body = ": keep-alive\r\n\r\n" + "".join("data: " + x + "\r\n\r\n" for x in frames)
    return httpx.Response(200, text=body, headers={"Content-Type": "text/event-stream"})


def chunk(text=None, calls=None, finish=None):
    return {"choices": [{"delta": {"content": text, "tool_calls": calls}, "finish_reason": finish}]}


class TestTokenFlow(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        registry = PluginRegistration(DifyPluginEnv())
        cls.config, cls.provider, _ = registry.models_mapping["tokenflow"]
        cls.llm = cls.provider.get_model_instance(ModelType.LLM)

    def setUp(self):
        self.requests = []
        self.reply = httpx.Response(200, json=ANSWER)
        self.credentials = {"api_key": KEY}
        client = httpx.Client
        transport = httpx.MockTransport(self.handle)
        self.patch = patch("gateway.httpx.Client", lambda **kw: client(transport=transport, **kw))
        self.patch.start()
        self.addCleanup(self.patch.stop)

    def handle(self, request):
        self.requests.append(request)
        if isinstance(self.reply, Exception):
            raise self.reply
        return self.reply

    @property
    def body(self):
        return json.loads(self.requests[-1].content)

    def run_chat(self, model=CHAT, stream=False, messages=PROMPT, **kwargs):
        return [
            c.delta for c in self.llm.invoke(model, self.credentials, messages, stream=stream, **kwargs)
        ]

    def test_registry(self):
        ids = [m.model for m in self.config.models]
        self.assertEqual(len(ids), len(set(ids)))
        self.assertCountEqual(ids, self.config.position.llm)
        self.assertEqual(self.config.position.llm[0], "auto")
        self.assertIn(CLAUDE, ids)
        self.assertIn(CHAT, ids)

    def test_provider_auth_uses_models_without_generation(self):
        self.reply = httpx.Response(200, json={"data": [{"id": "other"}]})
        self.provider.validate_provider_credentials({"api_key": " " + KEY + " "})
        (req,) = self.requests
        self.assertEqual((req.method, str(req.url)), ("GET", OPENAI + "/models"))
        self.assertEqual(req.headers["authorization"], "Bearer " + KEY)
        self.assertFalse(req.content)

    def test_bad_key_or_invalid_list(self):
        for key in ["", "  ", "bad\nkey", "a b"]:
            with self.assertRaises(CredentialsValidateFailedError):
                self.provider.validate_provider_credentials({"api_key": key})
        self.assertFalse(self.requests)
        for body in [{"error": KEY}, {"data": "not a list"}, {"data": [{}]}]:
            self.reply = httpx.Response(200, json=body)
            with self.assertRaises(CredentialsValidateFailedError) as error:
                self.provider.validate_provider_credentials(self.credentials)
            self.assertNotIn(KEY, str(error.exception))

    def test_model_auth_and_missing_model(self):
        self.reply = httpx.Response(200, json={"data": [{"id": "my-id"}]})
        self.credentials["protocol"] = "anthropic"
        self.llm.validate_credentials("my-id", self.credentials)
        req = self.requests[0]
        self.assertEqual(str(req.url), ANTHROPIC + "/models")
        self.assertEqual(req.headers["x-api-key"], KEY)
        self.assertNotIn("authorization", req.headers)
        self.reply = httpx.Response(200, json={"data": [{"id": "another"}]})
        with self.assertRaises(CredentialsValidateFailedError):
            self.llm.validate_credentials("my-id", self.credentials)

    def test_custom_configuration(self):
        self.credentials.update(context_size="16384", max_tokens="128", tool_call="yes", vision="yes")
        schema = self.llm.get_model_schema("new-model", self.credentials)
        self.assertIn(ModelFeature.VISION, schema.features)
        self.assertIn(ModelFeature.STREAM_TOOL_CALL, schema.features)
        self.assertEqual(schema.model_properties[ModelPropertyKey.CONTEXT_SIZE], 16384)
        self.run_chat("new-model")
        self.assertEqual(self.body["max_tokens"], 128)
        for value in ("0", "-1", "abc", "16385"):
            with self.assertRaises(CredentialsValidateFailedError):
                self.llm.validate_credentials("new-model", dict(self.credentials, max_tokens=value))
        self.assertEqual(len(self.requests), 1)

    def test_explicit_protocol_and_limits_override_catalog(self):
        self.credentials.update(protocol="openai", context_size="16384", max_tokens="16")
        self.run_chat(CLAUDE)
        self.assertEqual(str(self.requests[-1].url), OPENAI + "/chat/completions")
        self.assertEqual(self.body["max_tokens"], 16)
        with self.assertRaises(InvokeBadRequestError):
            self.run_chat(CLAUDE, tools=[TOOL])
        self.assertEqual(len(self.requests), 1)

    def test_all_catalog_entries_serialize_under_sdk(self):
        for item in self.config.models:
            with self.subTest(model=item.model):
                anthropic = item.model.startswith("claude-")
                data = {"content": [{"type": "text", "text": "你好"}]} if anthropic else ANSWER
                self.reply = httpx.Response(200, json=data)
                (result,) = self.run_chat(item.model)
                self.assertEqual(result.message.content, "你好")
                self.assertGreater(result.usage.total_tokens, 0)
                self.assertEqual(self.body["model"], item.model)
                self.assertNotIn(KEY, result.model_dump_json())

    def test_reject_invalid_configuration_before_network(self):
        for protocol in ("anthropic", "invalid"):
            with self.assertRaises(CredentialsValidateFailedError):
                self.llm.validate_credentials("auto", dict(self.credentials, protocol=protocol))
        with self.assertRaises(InvokeBadRequestError):
            self.run_chat(CLAUDE, model_parameters={"temperature": 0.5, "top_p": 0.8})
        self.assertFalse(self.requests)

    def test_openai_json_and_reference_price(self):
        self.credentials["endpoint_url"] = "https://invalid.example"
        (result,) = self.run_chat(model_parameters={"temperature": 0.2}, stop=["END"])
        self.assertEqual(result.message.content, "你好")
        self.assertEqual(result.usage.total_tokens, 10)
        self.assertEqual(result.usage.currency, "CNY")
        self.assertGreater(result.usage.total_price, Decimal(0))
        self.assertEqual(str(self.requests[-1].url), OPENAI + "/chat/completions")
        self.assertEqual(self.body["messages"][1]["content"], "你好")
        self.assertEqual(self.body["temperature"], 0.2)
        self.assertEqual(self.body["stop"], ["END"])
        self.assertNotIn("route", self.body)
        self.assertNotIn(KEY, str(self.body))

    def test_custom_output_cap_rejects_before_http(self):
        self.credentials.update(protocol="openai", context_size="16384", max_tokens="16")
        with self.assertRaisesRegex(ValueError, r"max_tokens.*16"):
            self.run_chat(CHAT, model_parameters={"max_tokens": 17})
        self.assertFalse(self.requests)

    def test_stop_sequence_is_forwarded_in_both_modes(self):
        for stream in (False, True):
            for model, field in ((CHAT, "stop"), (CLAUDE, "stop_sequences")):
                with self.subTest(model=model, stream=stream):
                    if model == CHAT:
                        self.reply = (
                            sse(chunk("1,2,3,4"), chunk(finish="stop"), "[DONE]")
                            if stream
                            else httpx.Response(
                                200, json={"choices": [{"message": {"content": "1,2,3,4"}}]}
                            )
                        )
                    else:
                        block = {"type": "text", "text": "1,2,3,4"}
                        self.reply = (
                            sse(
                                {"type": "content_block_start", "content_block": block, "index": 0},
                                {"type": "message_stop"},
                            )
                            if stream
                            else httpx.Response(200, json={"content": [block]})
                        )
                    chunks = self.run_chat(model, stream=stream, stop=[",5"])
                    self.assertEqual(self.body[field], [",5"])
                    self.assertEqual(self.body["stream"], stream)
                    self.assertEqual("".join(c.message.content for c in chunks), "1,2,3,4")

    def test_auto_usage_includes_reasoning_once(self):
        # Preserve the provider's total. Reasoning tokens are already included.
        usage = {
            "prompt_tokens": 18,
            "completion_tokens": 185,
            "total_tokens": 203,
            "completion_tokens_details": {"reasoning_tokens": 182, "text_tokens": 185},
        }
        reasoning = {"reasoning_content": "synthetic private marker"}
        for stream in (False, True):
            with self.subTest(stream=stream):
                self.reply = (
                    sse(
                        {"choices": [{"delta": reasoning}]},
                        chunk("OK"),
                        chunk(finish="stop"),
                        {"choices": [], "usage": usage},
                        "[DONE]",
                    )
                    if stream
                    else httpx.Response(
                        200,
                        json={
                            "choices": [{"message": {"content": "OK", **reasoning}}],
                            "usage": usage,
                        },
                    )
                )
                chunks = self.run_chat("auto", stream=stream, model_parameters={"max_tokens": 64})
                self.assertEqual("".join(c.message.content for c in chunks), "OK")
                self.assertEqual(chunks[-1].usage.completion_tokens, 185)
                self.assertEqual(chunks[-1].usage.total_tokens, 203)

    def test_auto_route(self):
        for pref in ("cost", "balanced", "quality", "console"):
            self.reply = httpx.Response(200, json=ANSWER)
            self.run_chat("auto", model_parameters={"route_preference": pref})
            self.assertNotIn("route_preference", self.body)
            if pref == "console":
                self.assertNotIn("route", self.body)
            else:
                self.assertEqual(self.body["route"], {"preference": pref})
        self.reply = httpx.Response(200, json=ANSWER)
        self.run_chat("auto")
        self.assertNotIn("route", self.body)

    def test_auto_max_tokens_and_reported_usage(self):
        # The output limit is a request parameter. Keep the server's usage intact
        # even if its accounting differs from the visible response length.
        usage = {"prompt_tokens": 21, "completion_tokens": 251}
        for stream in (False, True):
            with self.subTest(stream=stream):
                self.reply = (
                    sse(
                        chunk("联调成功"),
                        chunk(finish="stop"),
                        {"choices": [], "usage": usage},
                        "[DONE]",
                    )
                    if stream
                    else httpx.Response(200, json={**ANSWER, "usage": usage})
                )
                reply = self.run_chat(
                    "auto",
                    stream=stream,
                    model_parameters={"route_preference": "console", "max_tokens": 64},
                )
                self.assertEqual(self.body["max_tokens"], 64)
                self.assertEqual(self.body["stream"], stream)
                self.assertEqual(reply[-1].usage.completion_tokens, 251)
                self.assertEqual(reply[-1].usage.total_tokens, 272)

    def test_openai_usage_after_finish(self):
        self.reply = sse(
            chunk("你"),
            chunk("好"),
            chunk(finish="stop"),
            {"choices": [], "usage": ANSWER["usage"]},
            "[DONE]",
        )
        chunks = self.run_chat(stream=True)
        self.assertTrue(self.body["stream_options"]["include_usage"])
        self.assertEqual("".join(x.message.content for x in chunks), "你好")
        self.assertEqual(chunks[-1].usage.total_tokens, 10)
        self.assertEqual(chunks[-1].finish_reason, "stop")

    def test_parallel_tool_fragments_and_followup(self):
        self.reply = sse(
            chunk(
                calls=[
                    {"index": i, "id": str(i), "function": {"name": "lookup", "arguments": '{"x":'}}
                    for i in range(2)
                ]
            ),
            chunk(
                calls=[
                    {"index": 1, "function": {"arguments": "2}"}},
                    {"index": 0, "function": {"arguments": "1}"}},
                ]
            ),
            chunk(finish="tool_calls"),
            "[DONE]",
        )
        (result,) = self.run_chat(stream=True, tools=[TOOL])
        self.assertEqual(self.body["tools"][0]["function"]["name"], "lookup")
        self.assertEqual(
            [json.loads(c.function.arguments) for c in result.message.tool_calls], [{"x": 1}, {"x": 2}]
        )
        self.reply = httpx.Response(200, json=ANSWER)
        self.run_chat(
            messages=[
                *PROMPT,
                result.message,
                ToolPromptMessage(tool_call_id="0", content="OK"),
                ToolPromptMessage(tool_call_id="1", content="OK"),
            ]
        )
        self.assertEqual(self.body["messages"][-1]["tool_call_id"], "1")

    def test_anthropic_json_and_tool_turn(self):
        self.reply = httpx.Response(
            200,
            json={
                "content": [
                    {"type": "text", "text": "Hello"},
                    {"type": "tool_use", "id": "one", "name": "lookup", "input": {"x": 2}},
                ],
                "usage": {"input_tokens": 3, "cache_read_input_tokens": 5, "output_tokens": 2},
            },
        )
        (result,) = self.run_chat(CLAUDE, tools=[TOOL], stop=["END"])
        self.assertEqual(result.usage.total_tokens, 10)
        self.assertEqual(str(self.requests[-1].url), ANTHROPIC + "/messages")
        self.assertEqual(self.requests[-1].headers["anthropic-version"], "2023-06-01")
        self.assertEqual(self.body["system"], "Be concise.")
        self.assertEqual(self.body["tools"][0]["input_schema"], TOOL.parameters)
        self.assertEqual(self.body["max_tokens"], 4096)
        self.assertEqual(self.body["stop_sequences"], ["END"])
        self.reply = httpx.Response(200, json={"content": [{"type": "text", "text": "Done"}]})
        self.run_chat(
            CLAUDE,
            messages=[*PROMPT, result.message, ToolPromptMessage(tool_call_id="one", content="ok")],
        )
        self.assertEqual(self.body["messages"][-2]["content"][-1]["input"], {"x": 2})
        self.assertEqual(self.body["messages"][-1]["content"][0]["type"], "tool_result")

    def test_anthropic_stream(self):
        self.reply = sse(
            {"type": "message_start", "message": {"usage": {"input_tokens": 7, "output_tokens": 1}}},
            {
                "type": "content_block_delta",
                "index": 0,
                "delta": {"type": "text_delta", "text": "Hello"},
            },
            {
                "type": "content_block_start",
                "index": 1,
                "content_block": {"type": "tool_use", "id": "t", "name": "lookup", "input": {}},
            },
            {
                "type": "content_block_delta",
                "index": 1,
                "delta": {"type": "input_json_delta", "partial_json": '{"city":'},
            },
            {
                "type": "content_block_delta",
                "index": 1,
                "delta": {"type": "input_json_delta", "partial_json": '"上海"}'},
            },
            {
                "type": "message_delta",
                "delta": {"stop_reason": "tool_use"},
                "usage": {"output_tokens": 6},
            },
            {"type": "message_stop"},
        )
        first, last = self.run_chat(CLAUDE, stream=True, tools=[TOOL])
        self.assertEqual(first.message.content, "Hello")
        self.assertEqual(last.finish_reason, "tool_calls")
        self.assertEqual(last.usage.total_tokens, 13)
        self.assertEqual(json.loads(last.message.tool_calls[0].function.arguments), {"city": "上海"})

    def test_image_conversion(self):
        image = ImagePromptMessageContent(format="png", mime_type="image/png", base64_data="YWJj")
        messages = [UserPromptMessage(content=[TextPromptMessageContent(data="Describe"), image])]
        self.run_chat(messages=messages)
        self.assertEqual(self.body["messages"][0]["content"][1]["image_url"]["url"], image.data)
        self.reply = httpx.Response(200, json={"content": [{"type": "text", "text": "OK"}]})
        self.run_chat(CLAUDE, messages=messages)
        self.assertEqual(self.body["messages"][0]["content"][1]["source"]["data"], image.base64_data)
        with self.assertRaises(InvokeBadRequestError):
            self.run_chat("new-model", messages=messages)

    def test_sanitized_errors_no_redirect_or_retry(self):
        for status, error in [
            (302, InvokeServerUnavailableError),
            (401, InvokeAuthorizationError),
            (403, InvokeAuthorizationError),
            (402, InvokeRateLimitError),
            (429, InvokeRateLimitError),
            (404, InvokeBadRequestError),
            (503, InvokeServerUnavailableError),
            (504, InvokeConnectionError),
        ]:
            self.reply = httpx.Response(
                status, text=KEY, headers={"Location": "https://invalid.example"}
            )
            self.requests.clear()
            with self.assertRaises(error) as caught:
                self.run_chat()
            self.assertEqual(len(self.requests), 1)
            self.assertNotIn(KEY, str(caught.exception))

    def test_timeout_bad_json_and_premature_eof(self):
        self.reply = httpx.ReadTimeout(KEY)
        with self.assertRaises(InvokeConnectionError) as caught:
            self.run_chat()
        self.assertNotIn(KEY, str(caught.exception))
        for reply in [sse(chunk("unfinished")), sse({"error": {"message": KEY}}), sse("broken")]:
            self.reply = reply
            with self.assertRaises(InvokeServerUnavailableError) as error:
                self.run_chat(stream=True)
            self.assertNotIn(KEY, str(error.exception))

    def test_invalid_tool_arguments_never_emitted(self):
        self.reply = sse(
            chunk(calls=[{"id": "bad", "function": {"name": "lookup", "arguments": "{"}}]),
            chunk(finish="tool_calls"),
            "[DONE]",
        )
        with self.assertRaises(InvokeServerUnavailableError):
            self.run_chat(stream=True, tools=[TOOL])


if __name__ == "__main__":
    unittest.main()
