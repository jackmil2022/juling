# 通过 MiniMax CLI 生成 H3 图像和视频

安装、认证、区域选择和命令执行权限见 [MiniMax CLI 通用指南](../../adapt-custom-endpoint/references/minimax-multimodal-toolkit.md#安装与认证)。

## H3 图像生成和编辑

显式传入 `--model MiniMax-H3-Image`。使用 `--image` 时，按传入顺序编号引用 1 至 16 张参考图。提示词遵循[图像提示词规则](image/authoring.md)。

```powershell
mmx image generate --model MiniMax-H3-Image --prompt "落日下的橘猫" --aspect-ratio 16:9 --area 2K --out result.jpg --quiet
mmx image generate --model MiniMax-H3-Image --prompt "把图 2 的帽子戴在图 1 的人物头上" --image person.jpg --image hat.png --out edit.jpg --quiet
```

| 选项 | 用途 |
|---|---|
| `--prompt <text>`、`--image <path-or-url>` | 描述图像。`--image` 可重复，支持文件或 URL。省略时生成新图 |
| `--aspect-ratio <X:Y>`、`--area <level>` | 比例可用 `auto` 或 1:3 至 3:1，`X` 和 `Y` 为 1 至 300 的整数。面积档位为 `1K`、`2K`、`4K`（默认） |
| `--size <WxH>` | `auto` 或如 `2720x1536` 的精确尺寸。面积 655,360 至 20,000,000 像素，比例 1:3 至 3:1。与 `--aspect-ratio`、`--area` 互斥 |
| `--n <count>` | 1 至 10，默认 1 |
| `--output-format <fmt>`、`--output-compression <q>` | `jpg`（默认）、`png`、`webp`。JPG/WebP 压缩质量 0 至 100，默认 95 |
| `--no-prompt-enhance` | 文生图时关闭提示增强，需指定 `--size` 或具体比例 |
| `--response-format <format>` | `url`（默认）或 `base64`。后者跳过 CDN 下载环节 |
| `--out <path>`、`--out-dir <dir>`、`--out-prefix <prefix>` | 精确保存单张图，或设置批量输出目录及前缀（默认 `image`） |
| `--aigc-watermark` | 嵌入生成内容水印 |

H3 图像请求同步且非幂等。慢响应或超时先查产物，避免重复计费。部分失败时退出码仍可能为 0，检查 JSON 中的 `failed_count` 和 `failures` 或标准错误。使用 `base64` 时，`n × 宽 × 高` 对 PNG 限制为 20 MP，对 JPG/WebP 限制为 80 MP。自动尺寸按面积档位估算，例如 `4K` 按 `4096×4096` 计算。

## H3 视频生成

文生视频、首尾帧和图像／视频／音频参考的 CLI 参数、任务查询和失败处理见[官方 H3 CLI 指南](https://github.com/MiniMax-AI/cli/blob/main/skill/h3-video/SKILL.md)。按实际参考附件和生成模式编写提示词，见[视频提示词规则](authoring.md)。
