# Plugin Submission

## Plugin information

- **Author**: berryhang
- **Plugin name**: tokenflow
- **Version**: 0.0.1
- **Source repository**: https://github.com/BerryHang/tokenflow-dify
- **Contact**: huangbeibei@oneailab.cn

## Submission type

- [x] New plugin
- [ ] Version update

## What changed

This community provider lets Dify users select TokenFlow China models and override Auto routing per request without changing their account settings or managing separate upstream credentials. It exposes TokenFlow Auto's per-request routing preferences, 36 catalog presets, and manual registration by model ID. It converts Dify chat history and tool calls for Chat Completions and Anthropic Messages. Key validation does not generate a completion.

## Risk level

- [ ] Low risk
- [x] Medium risk
- [ ] High risk

## Required checks

- [x] I have read and followed the [Marketplace submission requirements](https://github.com/langgenius/dify-plugins/blob/main/docs/plugin-submission-requirements.md).
- [x] I have read and comply with the [Plugin Development Guidelines](https://docs.dify.ai/en/develop-plugin/publishing/standards/contributor-covenant-code-of-conduct).
- [x] I tested this plugin on Dify Community Edition and Dify Cloud, or documented any limitation below.
- [x] The package contains only files needed at runtime.
- [x] The package does not contain secrets, local credentials, `.env` files, `.git` directories, virtual environments, caches, logs, or IDE files.
- [x] The package does not contain executables or bundled binaries, or I explained why they are required below.
- [x] The plugin README includes setup steps, usage instructions, required APIs or credentials, connection requirements, and the source repository link.
- [x] The plugin includes `PRIVACY.md` or a hosted privacy policy, and `manifest.yaml` references it.
- [x] All user-facing text is primarily in English, with any localized README files following the [i18n guidance](https://docs.dify.ai/en/develop-plugin/features-and-specs/plugin-types/multilingual-readme).

## Security and privacy notes

The plugin sends an API key over HTTPS to api.oneailab.cn for model-list validation and inference. Inference sends user messages, instructions, optional images or HTTPS image references, tool definitions and results to TokenFlow. TokenFlow may share the relevant content with model providers and moderation services. The plugin does not download user URLs, follow redirects, execute tools or commands, or persist request data. It omits upstream error bodies. Connection timeout is 10 seconds. Read timeouts are 15 seconds for validation and 120 seconds for inference. Pricing metadata is informational. Billing is handled independently by TokenFlow.

## Local validation

- Python 3.12 with dify-plugin 0.11.1. `python -m unittest discover -s tests -v` passed all 22 offline SDK and HTTP tests.
- Package with Dify Plugin CLI 0.6.20 using `dify plugin package . -o dist/tokenflow-0.0.1.difypkg`.
- `python3 ../dify-marketplace-toolkit/validator/validate-difypkg.py dist/tokenflow-0.0.1.difypkg --pr-body-file MARKETPLACE_PR.md --output-dir validation-report` exited with code 0 and no blocking errors. The only outbound domain is the documented TokenFlow API. Both direct dependencies are pinned. The manifest leaves the minimum Dify version unspecified because only the version below was tested.

## Reviewer notes

Tested on Dify Community Edition 1.21.0 with plugin daemon 0.6.17-local. Live tests covered a two-turn Chinese conversation, an input → LLM → output workflow, inline PNG recognition, a streamed tool call and its result, invalid credentials, unknown model IDs, and custom model configuration. DeepSeek V4.1 Flash returned the expected text over both OpenAI Chat Completions and Anthropic Messages. All four Auto preferences returned the requested short answer.

Installed the unsigned 0.0.1 build in an isolated development environment. The installation survived a daemon restart. The installed provider listed 37 entries and served schema and token-count requests. The SDK rejected 17 output tokens on a custom model limited to 16. The main workspace retained signature verification and used remote debugging.

After a gateway update, a streaming test using DeepSeek V4.1 Flash and the stop sequence `,5` returned `1,2,3,4` and a single stop event, both directly and through the Dify plugin. The gateway may buffer output for content review and the provider may generate additional billable tokens after a visible stop.

Known limitations

- The test key did not have access to the three Claude presets. The Anthropic protocol was tested with DeepSeek.
- In one Auto test, with `max_tokens=64`, the provider reported 134 completion tokens including 130 reasoning tokens. The plugin passes through the reported usage. Dify's cost estimate can be zero for Auto. The service account's billing record is authoritative.
- The available Dify Cloud workspace could not load the development plugin. Cloud installation and Marketplace signing remain untested.
