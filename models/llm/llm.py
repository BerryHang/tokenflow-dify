import math
from collections.abc import Mapping

from dify_plugin import LargeLanguageModel
from dify_plugin.entities.model import (
    AIModelEntity,
    FetchFrom,
    ModelFeature,
    ModelPropertyKey,
    ModelType,
    ParameterRule,
)
from dify_plugin.entities.model.llm import (
    LLMResult,
    LLMResultChunk,
    LLMResultChunkDelta,
)
from dify_plugin.entities.model.message import (
    AssistantPromptMessage,
    ImagePromptMessageContent,
)
from dify_plugin.errors.model import (
    CredentialsValidateFailedError,
    InvokeBadRequestError,
    InvokeServerUnavailableError,
)

from gateway import INVALID_RESPONSE, protocol_for, request, validate_key
from models.llm.payload import build_payload
from models.llm.response import Reply, events


def limits(credentials: Mapping) -> tuple[int, int]:
    try:
        context = int(credentials.get("context_size", 32768))
        output = int(credentials.get("max_tokens", 4096))
        if 1 <= output <= context:
            return context, output
    except (TypeError, ValueError):
        pass
    raise CredentialsValidateFailedError(
        "Enter positive integer limits. Maximum output must fit in the context window."
    )


def estimate(text: str) -> int:
    # Offline heuristic for mixed Chinese and English. Never fetch tokenizer data.
    return math.ceil(len(text.encode("utf-8")) / 3)


class TokenFlowLLM(LargeLanguageModel):
    @property
    def _invoke_error_mapping(self):
        # gateway.request maps transport and decoding errors without copying their payloads.
        return {}

    def validate_credentials(self, model: str, credentials: Mapping) -> None:
        if not model or model.strip() != model:
            raise CredentialsValidateFailedError(
                "Enter an exact TokenFlow model ID without surrounding spaces."
            )
        limits(credentials)
        validate_key(credentials, model)

    def get_model_schema(self, model: str, credentials: Mapping | None = None) -> AIModelEntity | None:
        # A user may register a catalog ID manually to change the protocol or limits.
        # The SDK otherwise always prefers the preset for a matching ID.
        # The SDK only needs model settings to build a schema. Do not forward the key.
        settings = {
            name: credentials[name]
            for name in ("context_size", "max_tokens", "tool_call", "vision")
            if credentials and name in credentials
        }
        if model != "auto" and credentials and "protocol" in credentials:
            return self.get_customizable_model_schema_from_credentials(model, settings)
        return super().get_model_schema(model, settings)

    def get_customizable_model_schema(self, model: str, credentials: Mapping) -> AIModelEntity:
        context, output = limits(credentials)
        features = []
        if credentials.get("tool_call") == "yes":
            features.extend(
                [ModelFeature.TOOL_CALL, ModelFeature.MULTI_TOOL_CALL, ModelFeature.STREAM_TOOL_CALL]
            )
        if credentials.get("vision") == "yes":
            features.append(ModelFeature.VISION)
        return AIModelEntity(
            model=model,
            model_type=ModelType.LLM,
            fetch_from=FetchFrom.CUSTOMIZABLE_MODEL,
            features=features,
            model_properties={ModelPropertyKey.MODE: "chat", ModelPropertyKey.CONTEXT_SIZE: context},
            parameter_rules=[
                ParameterRule(
                    name="max_tokens",
                    use_template="max_tokens",
                    min=1,
                    max=output,
                    default=min(output, 4096),
                    required=True,
                ),
                ParameterRule(name="temperature", use_template="temperature"),
                ParameterRule(name="top_p", use_template="top_p", min=0.01),
            ],
        )

    def get_num_tokens(self, model, credentials, prompt_messages, tools=None) -> int:
        count = 3
        for message in prompt_messages:
            count += 4 + estimate(message.get_text_content())
            if isinstance(message.content, list):
                count += 1024 * sum(
                    isinstance(part, ImagePromptMessageContent) for part in message.content
                )
            if isinstance(message, AssistantPromptMessage):
                count += sum(estimate(call.model_dump_json()) for call in message.tool_calls)
        return count + sum(estimate(t.model_dump_json()) for t in tools or [])

    def _invoke(
        self,
        model,
        credentials,
        prompt_messages,
        model_parameters,
        tools=None,
        stop=None,
        stream=True,
        user=None,
    ):
        protocol = protocol_for(model, credentials)
        schema = self.get_model_schema(model, credentials)
        if schema is None:
            raise InvokeBadRequestError("Configure a TokenFlow model before starting a chat.")
        features = schema.features or []
        if tools and ModelFeature.TOOL_CALL not in features:
            raise InvokeBadRequestError("Enable tool calling on a compatible TokenFlow model.")
        body = build_payload(
            model,
            protocol,
            prompt_messages,
            model_parameters,
            tools,
            stop,
            stream,
            ModelFeature.VISION in features,
        )
        reply = Reply()
        decode = reply.anthropic if protocol == "anthropic" else reply.openai

        def usage(output: str, calls: list):
            prompt_count, output_count = reply.token_counts()
            if prompt_count is None:
                prompt_count = self.get_num_tokens(model, credentials, prompt_messages, tools)
            if output_count is None:
                output_count = estimate(output) + sum(estimate(call.model_dump_json()) for call in calls)
            # Pricing is public catalog data. Keep the key out of the accounting path.
            return self._calc_response_usage(model, {}, prompt_count, output_count)

        if not stream:
            with request(credentials, protocol, body) as response:
                response.read()
                text = decode(response.json(), False)
                calls = reply.tools()
                return LLMResult(
                    model=model,
                    message=AssistantPromptMessage(content=text, tool_calls=calls),
                    usage=usage(text, calls),
                )

        def generate():
            index = 0
            output = []
            with request(credentials, protocol, body) as response:
                for event in events(response.iter_lines()):
                    text = decode(event, True)
                    if text:
                        output.append(text)
                        yield LLMResultChunk(
                            model=model,
                            delta=LLMResultChunkDelta(
                                index=index,
                                message=AssistantPromptMessage(content=text),
                            ),
                        )
                        index += 1
                if not reply.stopped:
                    raise InvokeServerUnavailableError(INVALID_RESPONSE)
                calls = reply.tools()
                yield LLMResultChunk(
                    model=model,
                    delta=LLMResultChunkDelta(
                        index=index,
                        message=AssistantPromptMessage(content="", tool_calls=calls),
                        finish_reason=reply.finish or ("tool_calls" if calls else "stop"),
                        usage=usage("".join(output), calls),
                    ),
                )

        return generate()
