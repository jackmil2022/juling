# MiniMax 音乐创作

按用户描述或歌词生成新歌、纯器乐、视频背景音乐和翻唱。只需要写歌词时，交付歌词即可。只想听已有音频或咨询乐理时，按原请求处理。个性化歌单与推荐参见[播放列表流程](minimax-music-playlist.md)。

## 准备与产物

- 使用 `mmx`。安装、认证、退出码和命令执行条件见[多模态 CLI 指南](../../adapt-custom-endpoint/references/minimax-multimodal-toolkit.md)。音乐命令添加 `--quiet --non-interactive`。
- 用户指定输出目录时按指定位置保存。否则使用 `$HOME/Music/minimax-gen/`，先创建目录，默认文件名为 `YYYYMMDD_HHMMSS_<短名称>.mp3`。项目配乐交付生成文件，按用户请求加入时间线。
- 用用户所用语言交互、预览和交付。发送给模型的风格提示以英文为主，用户预览用本地化描述。歌词默认跟随用户语言，用户指定其他语言时，按其要求写歌词，并在风格或人声描述中体现。

## 选择创作方式

1. 判断类型。用户给了歌词或要求演唱就走人声分支，纯钢琴或明确无人声走器乐分支，给参考音频并要求重演则走翻唱分支。信息不足时只补问必要问题。
2. **基本模式**适用于简短描述。按[提示词指南](minimax-music-prompt-guide.md)补全曲风、情绪、乐器、人声和场景。显示类型、描述和歌词来源，确认后生成。
3. **高级模式**适用于需要编辑歌词、精调风格或先规划的请求。把歌词按段落标记排版，迭代时只改用户指定段落。展示可编辑的风格、情绪和人声描述，按需补充曲式、节奏或参考风格。确认完整参数后生成。
4. 歌词段落用 `[intro]`、`[verse]`、`[chorus]`、`[bridge]`、`[outro]` 标记。生成新歌词时根据用户授权内容原创。

## 生成歌曲或器乐

上游工作流使用 `music-2.6-free`。系统生成歌词用 `--lyrics-optimizer`，用户提供歌词用 `--lyrics`，无歌词无人声用 `--instrumental`。可按需要填写 `--genre`、`--mood`、`--vocals`、`--instruments`、`--bpm`、`--key`、`--tempo`、`--structure` 或 `--references`。替换下列示例的占位值和输出文件名。

```powershell
mmx music generate --prompt "<英文风格提示>" --lyrics-optimizer --genre "<曲风>" --mood "<情绪>" --vocals "<人声>" --instruments "<乐器>" --bpm 90 --out "$HOME/Music/minimax-gen/vocal.mp3" --quiet --non-interactive
mmx music generate --prompt "<英文风格提示>" --lyrics "<含段落标记的歌词>" --out "$HOME/Music/minimax-gen/custom.mp3" --quiet --non-interactive
mmx music generate --prompt "<英文器乐提示>" --instrumental --out "$HOME/Music/minimax-gen/instrumental.mp3" --quiet --non-interactive
```

## 翻唱

上游工作流使用 `music-cover-free`。收集目标曲风和参考音频。支持 MP3、WAV、FLAC，时长 6 秒至 6 分钟，最大 50 MB。未提供歌词时由 API 转录参考音频；使用用户有权提供的素材和歌词。可选 `--lyrics` 或 `--lyrics-file` 指定替换歌词。

```powershell
mmx music cover --prompt "<英文翻唱风格>" --audio-file "<本地音频路径>" --out "$HOME/Music/minimax-gen/cover.mp3" --quiet --non-interactive
mmx music cover --prompt "<英文翻唱风格>" --audio "<音频 URL>" --out "$HOME/Music/minimax-gen/cover.mp3" --quiet --non-interactive
```

| 可选参数 | 含义 |
|---|---|
| `--seed <number>` | 可复现随机种子，0 至 1000000 |
| `--channel <n>` | `1` 为单声道，`2` 为立体声（默认） |
| `--format <fmt>` | `mp3`（默认）、`wav` 或 `pcm`，文件后缀应与格式一致 |
| `--sample-rate <hz>` | 采样率，默认 44100 |
| `--bitrate <bps>` | 比特率，默认 256000 |

## 试听、重做与故障恢复

生成后确认文件可读，报告路径。可用 `mpv --no-video <文件>` 或 `ffplay -nodisp -autoexit <文件>` 试听，macOS 也可用 `afplay <文件>`。播放器不可用时交付文件路径。用户要求调整时沿用已确认的参数，替换指定部分，用不同文件名保留前一版供对比。

认证失败（3）检查认证。配额不足（4）报告限制。超时（5）先检查是否已生成文件或已有服务端任务，再决定是否补跑一次。内容过滤（10）报告原因，可按用户意图调整为符合平台规则的提示。歌词格式错误时修正段落标记并说明。网络错误时报告具体错误和连接状态。
