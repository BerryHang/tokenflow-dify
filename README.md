# TokenFlow for Dify

Use [TokenFlow](https://oneailab.cn/) from a Dify Chatbot or a Workflow LLM node. Choose **TokenFlow Auto** to route each request according to your priorities, or select a specific chat model. This community plugin connects to the mainland China service at `api.oneailab.cn`.

## Setup

1. Sign in to [TokenFlow](https://oneailab.cn/console/keys), create an API key and check its model permissions, quota and balance. TokenFlow bills inference directly to your account. The plugin is free.
2. In Dify, open **Integrations → Install**. If your workspace permits local packages, choose **Local File** and select the `.difypkg`. Older versions may label this page **Plugins**.
3. Open **Integrations → Model Provider → TokenFlow**. On older versions, look under **Settings → Model Provider**. Paste the key in the API key field and save. The plugin checks the model list without sending a chat message.
4. In a Chatbot or Workflow LLM node, select **TokenFlow Auto**, enter “Summarize the following paragraph in one sentence” followed by your text, and run the preview. For a particular model, select its entry instead.

The plugin runtime needs outbound HTTPS on port 443 to `api.oneailab.cn`. No separate OpenAI or Anthropic account is required. See the [API documentation](https://oneailab.cn/docs) and [model catalog](https://oneailab.cn/models).

## Routing and models

| Auto preference | Effect on this request |
| --- | --- |
| `console` | Use the saved TokenFlow console preference. This is the default. |
| `cost` | Favor lower cost. |
| `balanced` | Balance cost and response quality. |
| `quality` | Favor response quality. |

A preference never changes your saved settings. Auto sends `model=auto` using Chat Completions. It uses a conservative 32,768-token context budget in Dify. The selected model and actual limits depend on the routing pool.

The 36 named presets are a snapshot of the public catalog on 2026-12-22. Your API key determines which models you can use. The Claude presets use Anthropic Messages. Other presets use OpenAI Chat Completions. Both support ordinary and streaming responses. Use tools only when the selected upstream model supports them. Presets marked for vision accept inline JPEG, PNG, GIF or WebP images and HTTPS image references. This release covers chat and image input, excluding video, audio and image generation.

### Add a custom model

Choose **Add Model** under TokenFlow. Enter the exact, case-sensitive ID returned by your key's model list, the API key, protocol, context window and maximum output tokens. Enable tool calling and image input only for supported models. Saving checks the ID against the selected protocol's model list. For Anthropic Messages, set at most one of temperature and top_p.

The plugin uses these fixed TokenFlow endpoints.

| Protocol | Key validation | Generation |
| --- | --- | --- |
| OpenAI | `GET /v1/models` | `POST /v1/chat/completions` |
| Anthropic | `GET /anthropic/v1/models` | `POST /anthropic/v1/messages` |

Named presets allow up to 8,192 output tokens in the Dify control. The actual model may impose a lower limit. Dify displays token counts reported by TokenFlow, with local estimates if usage is missing. CNY estimates use public input and output rates for matching model IDs. Cache discounts, tiers, promotions and account pricing can change the total. Auto and IDs outside the bundled catalog have no static price, so Dify may display zero. Check your TokenFlow bill for the actual cost. In a local Auto test, Dify recorded 251 completion tokens with `max_tokens` set to 64. Use account quotas to control spending while this discrepancy is under investigation.

## Troubleshooting

- **Key rejected or model unavailable** — Check the account, key permissions, exact ID and protocol. A preset can remain visible after availability changes.
- **Limit reached** — Check the key quota, balance and rate limits.
- **Request rejected** — Lower the output limit or disable unsupported tools, images or sampling parameters.
- **Interrupted response** — Check connectivity. The plugin does not automatically retry a generation.

[Privacy policy](PRIVACY.md) · [Source repository](https://github.com/BerryHang/tokenflow-dify) · [Support](mailto:huangbeibei@oneailab.cn)
