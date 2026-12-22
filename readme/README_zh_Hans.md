# TokenFlow 模型供应商

在 Dify 的聊天应用和工作流 LLM 节点中使用 [TokenFlow 中国站](https://oneailab.cn/)。本插件由个人维护，支持智能路由、指定模型和自定义模型。

## 安装与配置

1. 登录 [TokenFlow 控制台](https://oneailab.cn/console/keys)，创建 API 密钥，检查余额、额度及模型权限。模型调用可能产生费用。
2. 在 Dify 中打开「集成 → 安装」。如果工作空间允许本地安装，选择「本地文件」并选中 `.difypkg`。旧版入口可能叫「插件」。
3. 打开「集成 → 模型供应商 → TokenFlow」，填写密钥并保存。旧版入口可能位于「设置 → 模型供应商」。验证只查询模型列表，不发送对话。
4. 在聊天应用或工作流的 LLM 节点选择「TokenFlow 智能路由」，输入「用一句话概括以下内容」和待总结的文本，运行预览。需要指定模型时，直接从列表选择。

运行环境需要允许通过 HTTPS 访问 `api.oneailab.cn:443`，无需单独申请 OpenAI 或 Anthropic 密钥。

## 选择模型

- **智能路由**使用 `auto`。路由偏好可选 `console`（默认，沿用控制台）、`cost`（成本优先）、`balanced`（均衡）、`quality`（质量优先）。选择仅对本次请求生效。插件为智能路由预留 32,768 Token 的上下文预算，实际限制取决于候选模型。
- **预置模型**来自 2026 年 12 月 22 日的[公开模型广场](https://oneailab.cn/models)，包含 36 个对话模型。预置 Claude 走 Anthropic Messages，其他模型走 OpenAI Chat Completions。列表可见性和密钥的访问权限相互独立。
- **自定义模型**在「添加模型」中填写 API 密钥、完整模型 ID（区分大小写）、协议、上下文长度和最大输出 Token 数。按模型实际能力启用工具调用和图片输入。保存时会根据所选协议核对模型列表。

两种协议均支持流式与非流式对话。图片输入支持内嵌 JPEG、PNG、GIF、WebP 和 HTTPS 图片链接。工具和图片能力取决于上游模型。本版不提供视频、音频和图片生成。使用 Anthropic 协议时，温度与 top_p 最多设置一项。

## 用量与故障排查

插件优先使用接口返回的 Token 数，缺失时在本地估算。预置模型的输出上限控件最大为 8,192 Token，具体模型可能有更低限制。预置模型按目录输入和输出单价估算人民币费用，未计算缓存折扣、阶梯价格或优惠。智能路由及目录之外的模型没有固定费率，Dify 显示零费用也可能产生实际账单。最终费用以 TokenFlow 账单为准。一次智能路由联调中，应用将 `max_tokens` 设为 64，Dify 记录了 251 个输出 Token。原因仍待核实，建议通过账号额度控制费用。

- 密钥校验失败时，请核对站点、密钥、模型 ID 和访问权限。
- 出现限流或余额错误时，请检查配额、账户余额和请求频率。
- 请求被拒绝时，可调低输出上限，关闭模型不支持的参数、工具或图片输入。
- 流式输出中断时，请检查网络。插件不会自动重复提交生成请求。

[接口文档](https://oneailab.cn/docs) · [插件隐私政策](https://github.com/BerryHang/tokenflow-dify/blob/main/PRIVACY.md) · [源码仓库](https://github.com/BerryHang/tokenflow-dify) · [联系维护者](mailto:huangbeibei@oneailab.cn)
