# 本地开发与发布

在项目根目录使用 Python 3.12 和 [Dify Plugin CLI](https://docs.dify.ai/en/develop-plugin/getting-started/cli)。所有命令均在本仓库根目录运行。根目录包含 `manifest.yaml` 和 `main.py`。

## 离线测试

```sh
python3.12 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python -m unittest discover -s tests -v
```

测试通过 Dify SDK 加载配置，使用 HTTPX 的模拟传输检查请求和响应。测试不会读取 TokenFlow 账号或发起真实推理。

## 真实联调

通过 Dify 插件调试页面获取调试地址和密钥。将 `.env.example` 复制到 `.env`，填写 `REMOTE_INSTALL_URL`（包含端口）和 `REMOTE_INSTALL_KEY`，执行 `python -m main`。在 Dify 供应商配置表单中单独输入 TokenFlow 密钥。调试密钥只用于连接 Dify。

1. 保存 TokenFlow 凭据，确认正确密钥可以保存，失效密钥返回鉴权错误。
2. 选择账号有权限的预置模型，分别在聊天应用与工作流中验证中文多轮对话、流式响应、用量和停止条件。
3. 测试 Auto 沿用控制台设置和三个优先级。实际请求会消耗账号额度。
4. 选择授权的 Claude 模型测试 Messages，按需验证图片和工具结果回传。对自定义模型设置较小的输出上限，验证上限生效。
5. 请在提交前记录社区版和 Cloud 的测试环境与结果，无法测试的部分应写入审核说明。

## 更新模型

```sh
curl -fsSL 'https://oneailab.cn/api/v1/public/models?locale=zh-CN' -o /tmp/tokenflow-public-models.json
python scripts/sync_models.py /tmp/tokenflow-public-models.json
git diff -- models/llm
```

此脚本按公开目录生成聊天模型 YAML、上下文窗口、图片能力和每百万 Token 人民币参考价。请核对变更、协议支持和能力标记，更新两份 README 的快照日期与数量。脚本遇到下架模型时会停止，避免自动删除文件。智能路由的定义单独维护。

## 打包及校验

安装 `yq`，将 [Marketplace Toolkit](https://github.com/langgenius/dify-marketplace-toolkit) 放在与本项目同级的目录。若本机 CLI 文件名不同，请替换命令中的 `dify`。

```sh
mkdir -p dist
dify plugin package . -o dist/tokenflow-0.0.1.difypkg
python3 ../dify-marketplace-toolkit/validator/validate-difypkg.py dist/tokenflow-0.0.1.difypkg --pr-body-file MARKETPLACE_PR.md --output-dir validation-report
```

阅读 `validation-report/summary.md`。源码仓库需包含对应版本的可公开审查源码。根据联调结果及实际插件版本更新 `MARKETPLACE_PR.md`，然后按照[发布说明](https://docs.dify.ai/en/develop-plugin/publishing/marketplace-listing/submit-plugin-to-marketplace)向市场仓库提交单个 `berryhang/tokenflow/tokenflow-0.0.1.difypkg`。后续版本同步修改清单版本号、包名和提交信息。
