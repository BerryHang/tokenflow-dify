# TokenFlow for Dify privacy policy

Effective December 22, 2026

## Data collection and use

The plugin processes the API key configured in Dify to authenticate requests to TokenFlow. Saving credentials sends the key to a model-list endpoint. No prompt is needed for this check. During inference the plugin sends the selected model ID, parameters, chat history (including system instructions), and any supplied tool schemas, call arguments, tool results and images or image URLs. These inputs may contain personal data. Only submit content you are authorized to share.

## Third-party processing

The plugin connects over HTTPS to `api.oneailab.cn`. TokenFlow receives the request, the runtime's network address and the credentials needed for authentication. TokenFlow may send the relevant inputs and outputs to model providers and content moderation services. Recipients depend on the route, especially when Auto is enabled. For example, a request routed through OpenRouter is subject to [OpenRouter’s privacy policy](https://openrouter.ai/privacy). An external image host may receive a request from the inference service if you submit an image URL. Review [TokenFlow's privacy policy](https://oneailab.cn/privacy) and applicable upstream terms before using the service.

The plugin returns model output, tool calls and usage to Dify. It does not execute the tools, download remote images, send a Dify user ID, or use analytics services.

## Storage, logging and deletion

The plugin adds no persistent data storage or request logs. It processes requests in memory, avoids echoing external error bodies and does not log keys or prompts. Dify manages saved credentials, application history and its own logs. TokenFlow can retain usage, billing, and diagnostic records under its own policy. The plugin holds data only in memory for the duration of a request. Dify and TokenFlow control retention and deletion in their respective systems. To revoke access, remove the key in Dify and revoke it in the [TokenFlow console](https://oneailab.cn/console/keys). Contact your Dify administrator and TokenFlow for deletion of records they hold.

For plugin privacy questions, contact [huangbeibei@oneailab.cn](mailto:huangbeibei@oneailab.cn). Never include an API key or private conversation in a support message.
