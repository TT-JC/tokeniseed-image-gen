---
name: tokeniseed-image-gen
description: 通过 Tokeniseed / 百炼兼容中转站生成或编辑图片。当用户要求画图、出图、生成图片、文生图、图生图、AI 绘画、AI 作图、帮我画、做海报、插图、封面、头像、壁纸、logo 草图、产品图、宣传图，或点名 qwen-image、qwen-image-2.0、qwen-image-2.0-pro、qwen-image-3.0、qwen-image-3.0-pro、wan2.7-image、wan2.7-image-pro、gpt-image-2、gpt-image-2.5、gpt-image、DALL·E 类图像模型时使用。支持中文提示词、图中文字渲染、4K 大图与图像编辑。
---

# Tokeniseed 图像生成

接口地址已内置：`https://www.tokeniseed.ai/v1`。**用户只需要提供密钥，不需要提供地址。**

密钥分两类，同一地址通用：

| 密钥 | 覆盖模型 |
|---|---|
| 国内模型密钥 | `qwen-image-*`、`wan2.7-*` |
| 国外模型密钥 | `gpt-image-*` |

- 只用国内模型 → 只配国内密钥。
- 只用国外模型 → 只配国外密钥。
- 两类都要用 → 两个密钥都配。

## 首次使用（必读）

配置保存在 `~/.tokeniseed-image-gen/config.json`（`domestic_api_key`、`foreign_api_key`、`responses_model`，权限 600）。

**如果脚本报 `no API key configured for ...`，或配置文件不存在，必须先引导用户配置**：

1. 询问用户要用哪一类模型，以及对应的密钥（`sk-...`）。不需要问请求地址。
2. 按情况执行其一（密钥由脚本写入本地配置，不要写进技能目录或记忆文件）：
   ```
   py "<技能目录>/scripts/gen_image.py" --setup --domestic-key "<国内模型密钥>"
   py "<技能目录>/scripts/gen_image.py" --setup --foreign-key "<国外模型密钥>"
   py "<技能目录>/scripts/gen_image.py" --setup --domestic-key "<国内密钥>" --foreign-key "<国外密钥>"
   ```
   也可以在终端交互运行 `--setup`，按提示分别输入两类密钥（不需要的那类直接回车跳过）。
3. 配置成功后脚本输出打码后的密钥，向用户确认即可开始。

环境变量可临时覆盖：`TOKENISEED_DOMESTIC_API_KEY`、`TOKENISEED_FOREIGN_API_KEY`；高级项 `TOKENISEED_RESPONSES_MODEL`、`TOKENISEED_BASE_URL`。

## 流程

1. 选模型：默认 `qwen-image-2.0`（需要国内密钥）。仅当用户点名，或需求明确命中下表某模型的强项时才换模型；用户没点名又拿不准时，用 AskUserQuestion 让用户选。
2. 调用脚本生成（命令里不要出现密钥，脚本自动读取本地配置并选对应密钥）：
   ```
   py "<技能目录>/scripts/gen_image.py" --prompt "提示词" --model qwen-image-2.0 --size 1024*1024 --n 1 --out "<绝对路径>.png"
   ```
3. 用 Read 查看生成的 png，与提示词比对。明显不符时调整提示词重试一次；仍不符则如实报告，不要假装成功。
4. 向用户给出保存的本地路径。多图时脚本自动加 `-1`、`-2` 序号。

## 模型

### 国内模型（需要国内密钥，DashScope 原生通道）

| 模型 | 选型 | 备注 |
|---|---|---|
| `qwen-image-2.0`（默认） | 无特殊要求就用它 | 生成+编辑一体，中文提示词遵循好，n≤6 |
| `qwen-image-2.0-pro` | 图里带准确文字、复杂版面、小字 | 文字渲染强，限流约 2 次/分钟，n≤6 |
| `qwen-image-3.0` | 新一代通用写实 | 出图干净、构图自然 |
| `qwen-image-3.0-pro` | 中文文字、仪表盘/控制面板细节 | 实测中文小字渲染正确 |
| `wan2.7-image` | 速度、批量草图、插画感 | n≤4（连续 12） |
| `wan2.7-image-pro` | 4K 大图、品牌色、角色一致性、多图 | 唯一支持 4K（4096*4096） |

### 国外模型（需要国外密钥，Responses API 通道）

| 模型 | 选型 | 备注 |
|---|---|---|
| `gpt-image-2` | 高写实、电影感构图 | 宿主模型默认 `gpt-5.6-sol`，quality 默认 high |
| `gpt-image-2.5` | 最高保真细节 | 织物/金属/毛发细节最强 |

脚本按模型名自动分流并选密钥：`gpt-image-*` 走 `POST /v1/responses` + `tools:[{"type":"image_generation",...}]` 并使用国外密钥；其余走 DashScope 原生端点并使用国内密钥。

## 参数

- `--prompt`：提示词，中文直接写，脚本保证 UTF-8。
- `--model`：默认 `qwen-image-2.0`。
- `--size`：`宽*高`，默认 `1024*1024`；写 `宽x高` 也可以，脚本自动转换。常见值 `720*1280`、`1280*720`、`2048*2048`。GPT 通道会被上游映射尺寸（如 1024x1024 → 1254x1254），属正常现象。
- `--n`：张数，默认 1；GPT 模型脚本会循环调用。
- `--out`：输出 png 绝对路径；多图自动加 `-1`、`-2`。
- `--image`：本地输入图，走图像编辑；**仅国内模型支持**，GPT 模型会报错。
- `--quality`：仅 GPT 通道，`low/medium/high/auto`，默认 `high`。
- `--host-model`：仅 GPT 通道，Responses 宿主模型。
- `--domestic-key` / `--foreign-key`：单次覆盖本地配置中的对应密钥。
- `--base-url`：高级选项，单次覆盖内置地址。
- `--setup`：保存密钥到本地配置后退出。

## 坑（必读）

- **国内模型用了国外密钥会返回 503 `Task request failed`**：说明密钥类型不匹配（或该密钥没有原生端点权限），换国内密钥。反之 GPT 模型用国内密钥会报鉴权/上游错误。
- **禁止用 curl / PowerShell 直接传中文提示词**：Windows 代码页会把中文弄成乱码，服务端不报错但出图与提示词完全无关。一律走本技能脚本。
- OpenAI 兼容路由 `/compatible-mode/v1/images/generations` 对 qwen/wan 返回 400；GPT 模型的 `/v1/images/generations` 在该中转站上同样不可用（gpt-image-2 返回 400、gpt-image-2.5 返回 429）。GPT 必须走 Responses API，脚本已内置并强制 `tool_choice`，否则宿主模型可能只回文字不出图。
- 原生端点只有 `POST .../api/v1/services/aigc/multimodal-generation/generation` 可用；脚本会自动从 base_url 还原站点根再拼接。
- 原生返回的是带时效的 OSS URL，脚本立即下载为本地文件；GPT 返回 base64，脚本直接落盘。不要只把 URL 丢给用户。
- 取图路径：原生 `output.choices[*].message.content[*].image`；GPT `output[*].type == "image_generation_call"` 的 `result`。
- 遇到 429 脚本会自动重试（3 次，间隔递增）；仍失败就如实告知用户稍后再试。
- 缺少对应密钥时脚本退出码 2，并提示该配哪一类；不要把密钥写进技能文件或记忆文件。

## 资源

- `scripts/gen_image.py`：唯一入口。UTF-8 调用 + 自动下载；stdout 输出 `saved:` 路径、模型/尺寸/张数，失败输出 `ERROR:` 加服务端报文片段。