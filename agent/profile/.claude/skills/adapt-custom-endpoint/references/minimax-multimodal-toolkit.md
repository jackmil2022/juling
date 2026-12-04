# MiniMax 多模态 CLI

通过 `mmx` 与 MiniMax 模型对话、生成海螺视频、合成语音、转录音频、解析图像和联网搜索。同时支持查看认证与配额、管理 CLI 配置、导出工具定义。剧灵项目中的图像、视频、配音优先使用项目流程。用户指定 `mmx`，或项目工具未覆盖请求时，使用本指南。H3 图像与视频参见 [H3 CLI 指南](../../h3-prompt-writing/references/minimax-cli.md)。

## 安装与认证

```powershell
Get-Command mmx -ErrorAction SilentlyContinue
mmx --version
mmx auth status
```

用户未安装时，可在装有 Node.js 的环境中用 `npm install -g mmx-cli`。初次认证在用户终端运行 `mmx auth login`，按提示选 OAuth 或录入 API 密钥。CLI 会自动识别区域。需要覆盖时指定 `--region cn` 或 `--region global`。认证状态用 `mmx auth status` 检查，计划配额用 `mmx quota show --output json` 查看。

在剧灵的 Windows 代理会话中，如果运行权限只允许技能 Python 脚本，按需用现有项目工具，或把命令交给用户在 PowerShell 中执行。凭据由用户保存在授权的运行环境，命令、日志和回复中不写入真实密钥。端口、区域、配额和模型权限由当前 CLI 和账户决定，参数用对应子命令的 `--help` 核对。

| 通用参数 | 用途 |
|---|---|
| `--non-interactive` | 参数不足时返回错误，避免自动化流程阻塞 |
| `--quiet` | 抑制进度信息。错误仍可能写入标准错误 |
| `--output json` | 便于程序读取结构化结果。需要增量文本时用 `--output text` |
| `--async` | 视频生成提交后立即返回任务 ID |
| `--dry-run` | 预览支持此选项的 API 请求 |
| `--yes` | 跳过 CLI 自身的交互确认，用于已经明确授权的操作 |

## 文本对话

```powershell
mmx text chat --message "user:用一句话介绍 MiniMax" --output json --quiet --non-interactive
mmx text chat --system "你是编剧助手" --message "user:帮我改写这段台词" --output json
mmx text chat --messages-file conversation.json --output json
```

| 选项 | 用途 |
|---|---|
| `--message <text>` | 可重复。以 `system:`、`user:` 或相应角色名前缀区分消息 |
| `--messages-file <path>` | 读取消息数组 JSON。使用 `-` 可从标准输入读取 |
| `--system <text>`、`--tool <json-or-path>` | 设置系统提示，或提供工具定义，`--tool` 可重复 |
| `--model <model>` | 显式选择模型，优先于 `default-text-model` |
| `--max-tokens <n>` | 输出上限，原指南默认 4096 |
| `--temperature <n>`、`--top-p <n>` | 温度与核采样阈值 |
| `--stream` | 流式输出，终端场景默认启用 |

源工作流使用 `MiniMax-M3.1-Flash`，该模型需要相应计划权限，按量密钥可选择 `MiniMax-M3`。思考行为受模型及 CLI 版本控制。详见[文本生成模型指南](https://platform.minimax.io/docs/guides/text-generation#agent)。

## 海螺视频生成、查询与下载

海螺视频默认使用 `MiniMax-Hailuo-2.3`。图生视频可选择 `MiniMax-Hailuo-2.3-Fast`。默认等待生成完成，`--async` 或 `--no-wait` 立即返回 `taskId`。`--image` 可传首帧，`--last-frame` 可配合首帧传尾帧。`--callback-url` 配置完成回调，`--poll-interval` 设置轮询秒数（默认 5）。

```powershell
mmx video generate --prompt "海浪拍岸" --download waves.mp4 --quiet
mmx video generate --prompt "机器人绘画" --async --quiet --output json
mmx video task get --task-id "<taskId>" --output json
mmx video download --file-id "<查询结果中的 file_id>" --out robot.mp4
```

## 语音合成

```powershell
mmx speech synthesize --text "你好" --subtitles --out hello.mp3 --quiet
mmx speech synthesize --text-file script.txt --out narration.mp3
```

单次最多 10000 字符。通过 `--text` 或 `--text-file` 提供文本，`--text-file -` 可读取标准输入。`--model` 可用 `speech-2.8-hd`（默认）、`speech-2.6`、`speech-02`。`--voice` 默认 `English_expressive_narrator`。使用 `--speed`、`--volume`、`--pitch` 调节朗读，`--language` 指定语言提示，`--pronunciation <from/to>` 自定义发音（可重复），`--sound-effect` 加音效。

`--format`、`--sample-rate`、`--bitrate`、`--channels` 分别设置音频格式、采样率、比特率和通道数，默认 `mp3`、32000 Hz、128000 bps、1 通道。使用支持字幕的模型时，`--subtitles` 将 `.srt` 保存至 `--out` 音频同目录。`--stream` 可把音频字节流发送至标准输出。

## 音频转录

`mmx speech transcribe`（别名 `recognize`）默认用 `asr-1.0`。支持 WAV、AIFF、FLAC、M4A、MP3、AAC、Opus 和 Ogg。大小上限 50 MB，时长上限 500 秒由 API 校验。

```powershell
mmx speech transcribe --file meeting.mp3 --language zh --output json
mmx speech transcribe --file talk.mp3 --response-format verbose_json --timestamp-level word --output json
mmx speech transcribe --file talk.mp3 --response-format srt --out talk.srt
mmx speech transcribe --file long.mp3 --stream --output text
```

`--file` 也可作为位置参数。`--language` 接受 BCP-47 语言提示，省略以自动识别或区分混合语言。`--response-format` 支持 `json`（默认）、`verbose_json`、`srt` 和 `vtt`。`--timestamp-level` 可取 `sentence`（默认）或 `word`，适用于 `verbose_json`、`srt`、`vtt`。要读取 `n_speakers` 和 `segments`，选 `verbose_json` 并输出 JSON。

`--stream` 要求 `--response-format json`，不能和 `--out` 一起用。管道输出增量文字时显式使用 `--output text`。如果标准错误提示流缺少最终事件，转录可能不完整，应保留已收到的内容。

## 图像理解、搜索、配额与工具定义

```powershell
mmx vision describe --image photo.jpg --prompt "图中是什么品种" --output json
mmx vision describe --file-id "<已上传的文件 ID>" --output json
mmx search query --q "MiniMax AI" --output json --quiet
mmx quota show --output json
mmx config export-schema
mmx config export-schema --command "video generate"
```

图像理解从 `--image`（路径或 URL）和 `--file-id` 中选一项，省略 `--prompt` 时为通用图像描述。搜索需要 `--q`。工具定义可供支持 Anthropic 或 OpenAI 工具模式的框架读取。

## 配置和退出码

配置优先级依次为命令行参数、环境变量、`~/.mmx/config.json`、内置默认值。`MINIMAX_REGION` 可设置区域。通过下列命令检查配置或按用户意图持久化设置。

```powershell
mmx config show
mmx config set --key region --value cn
mmx config set --key default-text-model --value MiniMax-M3.1-Flash
mmx config set --key default-speech-model --value speech-2.8-hd
mmx config set --key default-video-model --value MiniMax-Hailuo-2.3
```

| 退出码 | 含义 |
|---|---|
| `0` | 成功，批量输出仍需检查逐项状态 |
| `1` | 通用错误或服务端错误 |
| `2` | 参数无效或不足 |
| `3` | 认证失败 |
| `4` | 达到速率或配额限制 |
| `5` | 超时 |
| `10` | 触发内容过滤 |
