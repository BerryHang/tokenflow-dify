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

This community provider gives Dify users access to TokenFlow China with a single provider key. It exposes TokenFlow Auto's per-request routing preferences, 36 catalog presets, and manual registration by model ID. It converts Dify chat history and tool calls for Chat Completions and Anthropic Messages. Key validation does not generate a completion.

## Risk level

- [ ] Low risk
- [x] Medium risk
- [ ] High risk

## Required checks

- [x] I have read and followed the [Marketplace submission requirements](https://github.com/langgenius/dify-plugins/blob/main/docs/plugin-submission-requirements.md).
- [ ] I have read and comply with the [Plugin Development Guidelines](https://docs.dify.ai/en/develop-plugin/publishing/standards/contributor-covenant-code-of-conduct).
- [ ] I tested this plugin on Dify Community Edition and Dify Cloud, or documented any limitation below.
- [x] The package contains only files needed at runtime.
- [x] The package does not contain secrets, local credentials, `.env` files, `.git` directories, virtual environments, caches, logs, or IDE files.
- [x] The package does not contain executables or bundled binaries, or I explained why they are required below.
- [x] The plugin README includes setup steps, usage instructions, required APIs or credentials, connection requirements, and the source repository link.
- [x] The plugin includes `PRIVACY.md` or a hosted privacy policy, and `manifest.yaml` references it.
- [x] All user-facing text is primarily in English, with any localized README files following the [i18n guidance](https://docs.dify.ai/en/develop-plugin/features-and-specs/plugin-types/multilingual-readme).

## Security and privacy notes

The plugin sends an API key over HTTPS to api.oneailab.cn for model-list validation and inference. Inference sends user messages, instructions, optional images or HTTPS image references, tool definitions and results to TokenFlow. Upstream model providers may process this content. The plugin does not download user URLs, follow redirects, execute tools or commands, or persist request data. It omits upstream error bodies. Connection timeout is 10 seconds. Read timeouts are 15 seconds for validation and 120 seconds for inference. Pricing metadata is informational. Billing is handled independently by TokenFlow.

## Local validation

- Python 3.12 with dify-plugin 0.11.1. Run `python -m unittest discover -s tests -v` for offline SDK and HTTP tests.
- Package with Dify Plugin CLI 0.6.20 using `dify plugin package . -o dist/tokenflow-0.0.1.difypkg`.
- Run `python3 ../dify-marketplace-toolkit/validator/validate-difypkg.py dist/tokenflow-0.0.1.difypkg --pr-body-file MARKETPLACE_PR.md --output-dir validation-report`. Review the final report before submitting.

## Reviewer notes

Tested the plugin source in remote debug mode on Dify Community Edition 1.21.0. The workspace recognized all 37 catalog entries, including Auto. A live DeepSeek V4.1 Flash streaming request succeeded. A local Dify chat application also returned the expected Chinese reply through Auto.

Two findings need follow-up before release.

- The test key's Anthropic model list did not include the three Claude presets. The Haiku request failed authorization. Repeat the live Messages test with access to the selected model. Offline tests cover streaming and non-streaming Messages.
- Auto returned a four-character reply. Dify recorded 251 completion tokens with a configured limit of 64. The saved debug parameters and offline HTTP payload tests both show a limit of 64. The accounting discrepancy remains unresolved.

Dify Cloud was not tested. The available free workspace could not load this development plugin. Verify the published repository and repeat the outstanding tests before requesting review.
