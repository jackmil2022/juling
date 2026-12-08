# 剪辑技能资源

从 [71 项技能对照表](editing-sources.md) 进入对应改写和资源。原目录结构保留在本技能的 `resources/upstream/` 下。

固定版本见 [sources.json](../resources/upstream/sources.json)。许可证见 [Vidmoat 声明](../resources/upstream/vidmoat-skills/NOTICE)、[Apache 2.0](../resources/upstream/vidmoat-skills/LICENSE)、[CC BY 4.0](../resources/upstream/vidmoat-skills/LICENSE-CONTENT)、[broomva MIT](../resources/upstream/broomva-skills/LICENSE)、[FFmpeg Skill MIT](../resources/upstream/ffmpeg-skill/LICENSE)、[调色 MIT](../resources/upstream/color-grading-skill/LICENSE)和[素材分析 MIT](../resources/upstream/media-analysis-skill/LICENSE)。

收录剪辑参考、脚本、布局、模板与运行依赖。原技能入口、测试、评估、安装器、站点和展示视频可按固定版本在上游仓库查阅。移入资料的部分链接改指原版或随包许可证。调色适配器禁止 FFmpeg 子进程在技能目录写入 Python 字节码。

## 剧灵入口

用 `Read` 查看索引中的资源。下表工具执行内置脚本，并使用桌面构建准备的 FFmpeg 与 FFprobe。调色和 BGM 避让返回建议操作。需要应用时，将操作与对应基础修订一起交给 `edit_timeline`。

| 工具 | 内置实现 |
|---|---|
| `analyze_clip_media` | `media_analysis.cli`，分析当前片段的画面、时间与音频。 |
| `preview_clip_grade` | `color_grading.cli` 和 FFmpeg Skill，生成调色前后对照。 |
| `plan_bgm_ducking` | `duck_envelope.py`，计算语音区间的 BGM 增益曲线。 |
| `review_final_cut` | `self_eval.py` 和 `loudness.py`，测量临时渲染的切点及混音响度。 |

其他脚本可在独立工作区处理副本。`.mjs` 需要 Node.js，Motion Lab 渲染需要 Playwright 和浏览器，Content Engine 的 Remotion 合成需要 Node.js 和项目依赖。Content Engine 的布局 `spec` 模式可直接核对坐标，图片和视频检测需要 Tesseract 或 macOS Vision。云服务、发布及 OpenCaptions 集成依赖各自的运行环境和账号。剧灵内的操作边界见[工具能力](editing-finishing.md#工具能力)。

## Windows 实测

用剧灵自带的 FFmpeg 和 FFprobe 处理临时工作区中的素材。广告、短剧和旁白配置均成功同步资源。在临时剧灵项目中复跑四个后端入口，调色和 BGM 避让建议成功应用到新修订，成片审查返回切点与画面。

| 范围 | 实测结果 |
|---|---|
| FFmpeg Skill | 42 条命令均处理了音视频、图片或剪辑清单。产物经 FFprobe 检查并抽样解码。另核对了裁切、栅格、竖屏尺寸、变速时长、章节和去静音映射。`sync` 找回 240 毫秒的预设偏移，置信度 0.55。`verify` 对 SDR 单声道素材通过 11 步，对 HDR10/PQ 与 5.1 声道素材通过 14 步，覆盖 HDR 保留、转 SDR 和下混。 |
| `check_vertical_layout.py` | `1080×1920` 中英文硬字幕进入安全区时通过，中文字幕落入底部遮挡区时触发 `VL2`、`VL3`、`VL5`，声明有字幕却缺失时触发 `VL5`。中文测试覆盖静帧、纯色和实拍背景。实拍背景曾使 OCR 框偏离字形，复杂画面需对照导视图复核。Tesseract 的人脸规则 `VL6`–`VL8` 为 `UNCHECKED`。 |
| Video Cut | `transcribe_local.py` 从语音 WAV 提取四句带时间戳的文本，`pack_transcripts.py` 打包四句。`edl.py` 和 `render.py` 剪出包含三段的约 5 秒 H.264/AAC 影片，核对切点后的字幕时间，`timeline_view.py` 生成六帧导视图。 |
| Motion Lab | `motion_math.py` 量出 10 帧 GIF 时长为 1 秒。`render.mjs` 用真实浏览器渲染并逐帧复算 12 帧，输出帧图、导视图和 H.264 MP4。 |
| Content Engine | `compose-video.py` 的本地拼接生成约 10 秒的两镜头影片，并提取最后一帧。`compile-dna.py` 用素材生成品牌、角色和风格模板，离线模式的 `lint` 报告待补字段。 |
| Remotion | `ContentEngineReel` 和 `ContentEngineVideo` 分别用素材和字幕清单渲染竖屏和横屏成片，各 156 帧，均完整解码。`render.sh` 在 Git Bash 中用同一 Remotion CLI 和指定浏览器输出竖屏成片。竖屏成片稀疏抽帧时漏检短字幕，改用 `--fps 6` 后标题、字幕和文字安全区均通过。使用 Remotion 4.0.548 及 Chrome Headless Shell。上游 Zod 3 依赖触发版本提示，渲染仍完成。 |
| Reel Loop | `payload` 对竖屏影片生成 YouTube Shorts 请求体并核对 SHA-256，拒绝横屏素材。平台调用需账号及发布授权。 |

42 条 FFmpeg 命令为 `audio`、`background`、`batch`、`broll`、`caption`、`check`、`color`、`crop`、`cropdetect`、`cut`、`deinterlace`、`denoise`、`export`、`fit`、`freeze`、`graphics`、`grid`、`insert`、`join`、`look`、`loop`、`loudness`、`metadata`、`multicam`、`overlay`、`pad`、`probe`、`proxy`、`redact`、`render`、`report`、`reverse`、`scenes`、`sequence`、`silence`、`speedramp`、`sphere`、`stabilize`、`straighten`、`sync`、`verify`、`waveform`。

Windows 本地 OCR 需把 Tesseract 安装目录和剧灵 `frontend/desktop/ffmpeg` 加入运行进程的 `PATH`。若语言包另存于用户目录，将 `TESSDATA_PREFIX` 指向该目录。运行 `python -X utf8 check_vertical_layout.py video INPUT.mp4 --detector tesseract --ocr-lang chi_sim+eng --expect-captions --json` 检查中英混排。验收使用 Tesseract 5.4.0。Windows 上缺少 CUDA 运行库时，运行 `python -X utf8 transcribe_local.py INPUT.mp4 --model tiny.en --device cpu`。本机验证组合为 `faster-whisper==1.2.1` 和 `av==15.1.0`，`av==19.0.2` 在该组合中报 `metadata_errors` 参数错误。

## 云端生成、OpenCaptions 与发布前联调

2026-12-04 使用剧灵已有供应商配置和临时素材。以下状态来自实际试跑或配置检查。

| 路径 | 结果与所需条件 |
|---|---|
| 剧灵 ComfyUI | `custom-1/text-video`、`custom-1/image-video`、`custom-1/reference-video` 和 `custom-3/h3-i2v-film48` 均通过剧灵的模型解析及后端装配。两个已配置服务的 `/system_stats` 均返回 HTTP 503。`text-video` 调用生成入口后约 60 秒报 `comfyui_nodes_unreachable`，未获任务 ID。其余三个模型共用这两个不可用的服务，未提交。待服务恢复后复测实际生成、轮询、下载和解码。 |
| Content Engine Gemini 视觉分析与分镜 | `google-genai` 已存在。没有可复用的 Gemini API 凭据。脚本使用 `gemini-2.5-flash`，需有权调用该模型的项目凭据，或切换到该项目实际可用的模型。见 [Google 模型停用说明](https://ai.google.dev/gemini-api/docs/deprecations)。 |
| Content Engine Veo | 脚本写死的 `veo-3.0-generate-001` 已于 2026-06-30 在 Gemini API 下线，Veo 3.1 Preview 也已于 2026-10-22 下线。需迁移到账号可用的视频模型与对应 API，再使用有生成权限的凭据进行实测。见 [Google 视频生成说明](https://ai.google.dev/gemini-api/docs/video)及 [变更日志](https://ai.google.dev/gemini-api/docs/changelog)。 |
| Content Engine Higgsfield | 未找到 `HF_KEY` 或 `HF_KEY_ID` 与 `HF_KEY_SECRET`。还需在执行脚本的 Python 环境安装 `higgsfield_client`，并确认账号可调用脚本指定的生成端点。 |
| OpenCaptions CWI | 11.55 秒有声样片生成 6 条 WebVTT 提示和 31 个词。原始 CWI 校验得 90/100，两个词的起止时间相同，触发 `SYN_001`。末句裁切样片得 100/100。合成清单修正两个词的显示区间并保留原始 CWI。两镜头成片完整解码为 1080×1920、420 帧。逐帧确认 `lazy`、`second` 和第二镜头的 `watching.` 已渲染。6 fps 布局检查在 11.50 秒把测试画面的背景图案误识别为 `if`，触发 `VL2` 与 `VL5`，该帧已人工核看。 |
| Instagram Reels | `payload` 通过实际竖屏 H.264/AAC 成片，生成 `REELS`、续传上传类型和 AI 标记。缺审批、哈希不符及绑定账号不符均挡下。在线预检需绑定 Facebook Page 的专业账号、IG 用户 ID、`IG_ACCESS_TOKEN` 对应的 Page access token，以及 `instagram_basic`、`instagram_content_publish`、`pages_read_engagement`。连接 Page 需具备 `MANAGE` 或 `CREATE_CONTENT` 任务权限。未找到本地授权。见 [Meta 发布要求](https://developers.facebook.com/documentation/instagram-platform/content-publishing)。 |
| YouTube Shorts | `payload` 通过同一竖屏成片。缺审批、哈希或频道不符、横屏均挡下。在线预检需启用 YouTube Data API v3、目标频道 ID、OAuth `youtube.readonly` 和 `youtube.upload`。未找到本地授权。Windows 实测凭据文件分支依赖 `os.getuid()`，可通过 `YT_ACCESS_TOKEN` 接入。见 [频道查询](https://developers.google.com/youtube/v3/docs/channels/list)及 [视频上传](https://developers.google.com/youtube/v3/docs/videos/insert)。 |
| TikTok | 资源包仅收录人工发布说明，未提供 Reel Loop 上传入口。 |

`compose-video.py --captions` 使用 `--opencaptions-entry` 或 `OPENCAPTIONS_ENTRY` 指向 [broomva/OpenCaptions](https://github.com/broomva/opencaptions) 的 CWI CLI，并要求 Bun 和 FFmpeg 工具在 `PATH` 上。npm 同名包的维护者和实现不同。Windows 联调用上游 `f16bac2c96af21a370bc0916bb854962255b1511`、Bun 1.4.5 和独立的 `faster-whisper` CPU 环境。在临时上游副本中将 workspace 导出指向源码，指定语音环境的 `python.exe`，将模型设为 `tiny.en` 并使用 CPU `int8`。CWI 和 WebVTT 写入 `captions/`，Remotion 从清单中的逐镜头时间戳计算转场偏移。

原竖屏成片和新生成的 CWI 字幕成片均通过两平台的 `payload` 校验。平台验证止于本地 `payload` 及审批绑定检查。Instagram 的 `publish --no-go-live` 会创建远端容器及上传媒体。YouTube 的同名参数会创建远端续传会话。本轮未调用这两个远端流程。

## accessibility-lead

剧灵流程见 [accessibility-lead](editing-finishing.md#accessibility-lead)。

- [scripts/caption-cps.mjs](../resources/upstream/vidmoat-skills/skills/vidmoat/accessibility-lead/scripts/caption-cps.mjs)

## ad-promo

剧灵流程见 [ad-promo](editing-recipes.md#ad-promo)。

- [references/ecommerce-product.md](../resources/upstream/vidmoat-skills/skills/vidmoat/ad-promo/references/ecommerce-product.md)

## audio-ducking

剧灵流程见 [audio-ducking](editing-craft.md#audio-ducking)。

- [references/ffmpeg-recipes.md](../resources/upstream/vidmoat-skills/skills/core/audio-ducking/references/ffmpeg-recipes.md)
- [scripts/duck_envelope.py](../resources/upstream/vidmoat-skills/skills/core/audio-ducking/scripts/duck_envelope.py)

## beat-sync

剧灵流程见 [beat-sync](editing-craft.md#beat-sync)。

- [references/amv-fan-edit.md](../resources/upstream/vidmoat-skills/skills/vidmoat/beat-sync/references/amv-fan-edit.md)

## caption-styling

剧灵流程见 [caption-styling](editing-finishing.md#caption-styling)。

- [references/ffmpeg-burn-in.md](../resources/upstream/vidmoat-skills/skills/core/caption-styling/references/ffmpeg-burn-in.md)
- [references/platform-safe-zones.md](../resources/upstream/vidmoat-skills/skills/core/caption-styling/references/platform-safe-zones.md)
- [scripts/check_captions.py](../resources/upstream/vidmoat-skills/skills/core/caption-styling/scripts/check_captions.py)

## colour-grade

剧灵流程见 [colour-grade](editing-craft.md#colour-grade)。

- [references/looks.md](../resources/upstream/vidmoat-skills/skills/vidmoat/colour-grade/references/looks.md)

## course-editor

剧灵流程见 [course-editor](editing-recipes.md#course-editor)。

- [references/craft.md](../resources/upstream/vidmoat-skills/skills/vidmoat/course-editor/references/craft.md)
- [references/sources.md](../resources/upstream/vidmoat-skills/skills/vidmoat/course-editor/references/sources.md)

## food-creator

剧灵流程见 [food-creator](editing-recipes.md#food-creator)。

- [references/craft.md](../resources/upstream/vidmoat-skills/skills/vidmoat/food-creator/references/craft.md)
- [references/sources.md](../resources/upstream/vidmoat-skills/skills/vidmoat/food-creator/references/sources.md)

## gaming-editor

剧灵流程见 [gaming-editor](editing-recipes.md#gaming-editor)。

- [references/craft.md](../resources/upstream/vidmoat-skills/skills/vidmoat/gaming-editor/references/craft.md)
- [references/sources.md](../resources/upstream/vidmoat-skills/skills/vidmoat/gaming-editor/references/sources.md)

## long-to-shorts

剧灵流程见 [long-to-shorts](editing-recipes.md#long-to-shorts)。

- [references/multicam.md](../resources/upstream/vidmoat-skills/skills/vidmoat/long-to-shorts/references/multicam.md)

## media-sourcing

剧灵流程见 [media-sourcing](editing-craft.md#media-sourcing)。

- [references/generation-providers.md](../resources/upstream/vidmoat-skills/skills/vidmoat/media-sourcing/references/generation-providers.md)

## music-montage

剧灵流程见 [music-montage](editing-recipes.md#music-montage)。

- [references/music-performance.md](../resources/upstream/vidmoat-skills/skills/vidmoat/music-montage/references/music-performance.md)

## music-video-editor

剧灵流程见 [music-video-editor](editing-recipes.md#music-video-editor)。

- [scripts/beat-grid.mjs](../resources/upstream/vidmoat-skills/skills/vidmoat/music-video-editor/scripts/beat-grid.mjs)

## podcast-editor

剧灵流程见 [podcast-editor](editing-recipes.md#podcast-editor)。

- [references/craft.md](../resources/upstream/vidmoat-skills/skills/vidmoat/podcast-editor/references/craft.md)
- [references/sources.md](../resources/upstream/vidmoat-skills/skills/vidmoat/podcast-editor/references/sources.md)

## production-motion

剧灵流程见 [production-motion](editing-finishing.md#production-motion)。

- [references/moves.md](../resources/upstream/vidmoat-skills/skills/vidmoat/production-motion/references/moves.md)

## real-estate-editor

剧灵流程见 [real-estate-editor](editing-recipes.md#real-estate-editor)。

- [references/craft.md](../resources/upstream/vidmoat-skills/skills/vidmoat/real-estate-editor/references/craft.md)
- [references/sources.md](../resources/upstream/vidmoat-skills/skills/vidmoat/real-estate-editor/references/sources.md)

## reframing

剧灵流程见 [reframing](editing-finishing.md#reframing)。

- [references/vertical-9x16.md](../resources/upstream/vidmoat-skills/skills/vidmoat/reframing/references/vertical-9x16.md)

## talking-head

剧灵流程见 [talking-head](editing-recipes.md#talking-head)。

- [references/inserts.md](../resources/upstream/vidmoat-skills/skills/vidmoat/talking-head/references/inserts.md)

## ugc-creator

剧灵流程见 [ugc-creator](editing-recipes.md#ugc-creator)。

- [references/craft.md](../resources/upstream/vidmoat-skills/skills/vidmoat/ugc-creator/references/craft.md)
- [references/sources.md](../resources/upstream/vidmoat-skills/skills/vidmoat/ugc-creator/references/sources.md)

## video-essayist

剧灵流程见 [video-essayist](editing-recipes.md#video-essayist)。

- [references/craft.md](../resources/upstream/vidmoat-skills/skills/vidmoat/video-essayist/references/craft.md)
- [references/sources.md](../resources/upstream/vidmoat-skills/skills/vidmoat/video-essayist/references/sources.md)

## vidmoat-editing

剧灵流程见 [vidmoat-editing](editing-craft.md#vidmoat-editing)。

- [references/human-editing.md](../resources/upstream/vidmoat-skills/skills/vidmoat/vidmoat-editing/references/human-editing.md)
- [references/research-and-media.md](../resources/upstream/vidmoat-skills/skills/vidmoat/vidmoat-editing/references/research-and-media.md)

## vlog-editor

剧灵流程见 [vlog-editor](editing-recipes.md#vlog-editor)。

- [references/craft.md](../resources/upstream/vidmoat-skills/skills/vidmoat/vlog-editor/references/craft.md)
- [references/sources.md](../resources/upstream/vidmoat-skills/skills/vidmoat/vlog-editor/references/sources.md)

## wedding-filmmaker

剧灵流程见 [wedding-filmmaker](editing-recipes.md#wedding-filmmaker)。

- [references/craft.md](../resources/upstream/vidmoat-skills/skills/vidmoat/wedding-filmmaker/references/craft.md)
- [references/sources.md](../resources/upstream/vidmoat-skills/skills/vidmoat/wedding-filmmaker/references/sources.md)

## youtube-editor

剧灵流程见 [youtube-editor](editing-recipes.md#youtube-editor)。

- [references/craft.md](../resources/upstream/vidmoat-skills/skills/vidmoat/youtube-editor/references/craft.md)
- [references/sources.md](../resources/upstream/vidmoat-skills/skills/vidmoat/youtube-editor/references/sources.md)

## content-engine

剧灵流程见 [content-engine](editing-finishing.md#content-engine)。

- [extensions/README.md](../resources/upstream/broomva-skills/skills/video/content-engine/extensions/README.md)
- [knowledge/raw/brand-assets/arcan-studio/editorial-1.png](../resources/upstream/broomva-skills/skills/video/content-engine/knowledge/raw/brand-assets/arcan-studio/editorial-1.png)
- [knowledge/raw/brand-assets/arcan-studio/editorial-2.png](../resources/upstream/broomva-skills/skills/video/content-engine/knowledge/raw/brand-assets/arcan-studio/editorial-2.png)
- [knowledge/raw/brand-assets/arcan-studio/lifestyle-1.png](../resources/upstream/broomva-skills/skills/video/content-engine/knowledge/raw/brand-assets/arcan-studio/lifestyle-1.png)
- [knowledge/raw/brand-assets/arcan-studio/mood-1.png](../resources/upstream/broomva-skills/skills/video/content-engine/knowledge/raw/brand-assets/arcan-studio/mood-1.png)
- [knowledge/raw/brand-assets/arcan-studio/product-1.png](../resources/upstream/broomva-skills/skills/video/content-engine/knowledge/raw/brand-assets/arcan-studio/product-1.png)
- [knowledge/schema.md](../resources/upstream/broomva-skills/skills/video/content-engine/knowledge/schema.md)
- [layout/vertical-9x16.json](../resources/upstream/broomva-skills/skills/video/content-engine/layout/vertical-9x16.json)
- [README.md](../resources/upstream/broomva-skills/skills/video/content-engine/README.md)
- [references/vertical-layout.md](../resources/upstream/broomva-skills/skills/video/content-engine/references/vertical-layout.md)
- [remotion/package.json](../resources/upstream/broomva-skills/skills/video/content-engine/remotion/package.json)
- [remotion/render.sh](../resources/upstream/broomva-skills/skills/video/content-engine/remotion/render.sh)
- [remotion/src/components/BrandWatermark.tsx](../resources/upstream/broomva-skills/skills/video/content-engine/remotion/src/components/BrandWatermark.tsx)
- [remotion/src/components/CaptionOverlay.tsx](../resources/upstream/broomva-skills/skills/video/content-engine/remotion/src/components/CaptionOverlay.tsx)
- [remotion/src/components/ClipSequence.tsx](../resources/upstream/broomva-skills/skills/video/content-engine/remotion/src/components/ClipSequence.tsx)
- [remotion/src/components/TitleCard.tsx](../resources/upstream/broomva-skills/skills/video/content-engine/remotion/src/components/TitleCard.tsx)
- [remotion/src/components/TitleHook.tsx](../resources/upstream/broomva-skills/skills/video/content-engine/remotion/src/components/TitleHook.tsx)
- [remotion/src/ContentEngineVideo.tsx](../resources/upstream/broomva-skills/skills/video/content-engine/remotion/src/ContentEngineVideo.tsx)
- [remotion/src/hooks/useManifest.ts](../resources/upstream/broomva-skills/skills/video/content-engine/remotion/src/hooks/useManifest.ts)
- [remotion/src/index.ts](../resources/upstream/broomva-skills/skills/video/content-engine/remotion/src/index.ts)
- [remotion/src/layout.ts](../resources/upstream/broomva-skills/skills/video/content-engine/remotion/src/layout.ts)
- [remotion/src/Root.tsx](../resources/upstream/broomva-skills/skills/video/content-engine/remotion/src/Root.tsx)
- [scripts/check_vertical_layout.py](../resources/upstream/broomva-skills/skills/video/content-engine/scripts/check_vertical_layout.py)
- [scripts/compile-dna.py](../resources/upstream/broomva-skills/skills/video/content-engine/scripts/compile-dna.py)
- [scripts/compose-video.py](../resources/upstream/broomva-skills/skills/video/content-engine/scripts/compose-video.py)
- [scripts/content-engine-bridge.sh](../resources/upstream/broomva-skills/skills/video/content-engine/scripts/content-engine-bridge.sh)
- [scripts/vision_probe.swift](../resources/upstream/broomva-skills/skills/video/content-engine/scripts/vision_probe.swift)
- [templates/brand-dna.md](../resources/upstream/broomva-skills/skills/video/content-engine/templates/brand-dna.md)
- [templates/campaign-plan.md](../resources/upstream/broomva-skills/skills/video/content-engine/templates/campaign-plan.md)
- [templates/character-sheet.md](../resources/upstream/broomva-skills/skills/video/content-engine/templates/character-sheet.md)
- [templates/scene-brief.md](../resources/upstream/broomva-skills/skills/video/content-engine/templates/scene-brief.md)
- [templates/storyboard.md](../resources/upstream/broomva-skills/skills/video/content-engine/templates/storyboard.md)

## content-engine-cinema

剧灵流程见 [content-engine-cinema](editing-finishing.md#content-engine-cinema)。

- [references/ai-video-prompt-packs.md](../resources/upstream/broomva-skills/skills/video/content-engine/skills/content-engine-cinema/references/ai-video-prompt-packs.md)
- [references/audio-sound-design.md](../resources/upstream/broomva-skills/skills/video/content-engine/skills/content-engine-cinema/references/audio-sound-design.md)
- [references/cinematic-prompting.md](../resources/upstream/broomva-skills/skills/video/content-engine/skills/content-engine-cinema/references/cinematic-prompting.md)
- [references/motion-animation.md](../resources/upstream/broomva-skills/skills/video/content-engine/skills/content-engine-cinema/references/motion-animation.md)
- [references/node-pipelines.md](../resources/upstream/broomva-skills/skills/video/content-engine/skills/content-engine-cinema/references/node-pipelines.md)
- [references/realistic-scenes.md](../resources/upstream/broomva-skills/skills/video/content-engine/skills/content-engine-cinema/references/realistic-scenes.md)
- [references/style-library.md](../resources/upstream/broomva-skills/skills/video/content-engine/skills/content-engine-cinema/references/style-library.md)
- [references/upscaling-grading.md](../resources/upstream/broomva-skills/skills/video/content-engine/skills/content-engine-cinema/references/upscaling-grading.md)

## content-engine-opencaptions

剧灵流程见 [content-engine-opencaptions](editing-finishing.md#content-engine-opencaptions)。

- [references/cwi-remotion-bridge.md](../resources/upstream/broomva-skills/skills/video/content-engine/extensions/opencaptions/references/cwi-remotion-bridge.md)
- [references/integration-guide.md](../resources/upstream/broomva-skills/skills/video/content-engine/extensions/opencaptions/references/integration-guide.md)

## motion-lab

剧灵流程见 [motion-lab](editing-finishing.md#motion-lab)。

- [assets/motion.js](../resources/upstream/broomva-skills/skills/video/motion-lab/assets/motion.js)
- [assets/prompt-template.md](../resources/upstream/broomva-skills/skills/video/motion-lab/assets/prompt-template.md)
- [references/fixes.md](../resources/upstream/broomva-skills/skills/video/motion-lab/references/fixes.md)
- [references/motion-numbers.md](../resources/upstream/broomva-skills/skills/video/motion-lab/references/motion-numbers.md)
- [scripts/motion_lint.py](../resources/upstream/broomva-skills/skills/video/motion-lab/scripts/motion_lint.py)
- [scripts/motion_math.py](../resources/upstream/broomva-skills/skills/video/motion-lab/scripts/motion_math.py)
- [scripts/render.mjs](../resources/upstream/broomva-skills/skills/video/motion-lab/scripts/render.mjs)

## reel-loop

剧灵流程见 [reel-loop](editing-finishing.md#reel-loop)。

- [references/example-niche.tsv](../resources/upstream/broomva-skills/skills/video/reel-loop/references/example-niche.tsv)
- [references/platform-contract.md](../resources/upstream/broomva-skills/skills/video/reel-loop/references/platform-contract.md)
- [references/post-card.md](../resources/upstream/broomva-skills/skills/video/reel-loop/references/post-card.md)
- [references/script-card.md](../resources/upstream/broomva-skills/skills/video/reel-loop/references/script-card.md)
- [references/stage-map.md](../resources/upstream/broomva-skills/skills/video/reel-loop/references/stage-map.md)
- [scripts/reel_loop.py](../resources/upstream/broomva-skills/skills/video/reel-loop/scripts/reel_loop.py)

## video-cut

剧灵流程见 [video-cut](editing-craft.md#video-cut)。

- [CHANGELOG.md](../resources/upstream/broomva-skills/skills/video/video-cut/CHANGELOG.md)
- [README.md](../resources/upstream/broomva-skills/skills/video/video-cut/README.md)
- [references/edl-format.md](../resources/upstream/broomva-skills/skills/video/video-cut/references/edl-format.md)
- [references/hard-rules.md](../resources/upstream/broomva-skills/skills/video/video-cut/references/hard-rules.md)
- [references/local-asr.md](../resources/upstream/broomva-skills/skills/video/video-cut/references/local-asr.md)
- [requirements.txt](../resources/upstream/broomva-skills/skills/video/video-cut/requirements.txt)
- [scripts/edl.py](../resources/upstream/broomva-skills/skills/video/video-cut/scripts/edl.py)
- [scripts/pack_transcripts.py](../resources/upstream/broomva-skills/skills/video/video-cut/scripts/pack_transcripts.py)
- [scripts/render.py](../resources/upstream/broomva-skills/skills/video/video-cut/scripts/render.py)
- [scripts/self_eval.py](../resources/upstream/broomva-skills/skills/video/video-cut/scripts/self_eval.py)
- [scripts/timeline_view.py](../resources/upstream/broomva-skills/skills/video/video-cut/scripts/timeline_view.py)
- [scripts/transcribe_local.py](../resources/upstream/broomva-skills/skills/video/video-cut/scripts/transcribe_local.py)

## color-grading

剧灵流程见 [color-grading](editing-craft.md#color-grading)。

- [CHANGELOG.md](../resources/upstream/color-grading-skill/CHANGELOG.md)
- [contract/contract.json](../resources/upstream/color-grading-skill/contract/contract.json)
- [contract/generate.py](../resources/upstream/color-grading-skill/contract/generate.py)
- [docs/architecture.md](../resources/upstream/color-grading-skill/docs/architecture.md)
- [docs/decisions.md](../resources/upstream/color-grading-skill/docs/decisions.md)
- [docs/ffmpeg-skill.md](../resources/upstream/color-grading-skill/docs/ffmpeg-skill.md)
- [docs/security.md](../resources/upstream/color-grading-skill/docs/security.md)
- [docs/testing.md](../resources/upstream/color-grading-skill/docs/testing.md)
- [ECOSYSTEM_ROADMAP.md](../resources/upstream/color-grading-skill/ECOSYSTEM_ROADMAP.md)
- [LICENSE](../resources/upstream/color-grading-skill/LICENSE)
- [pyproject.toml](../resources/upstream/color-grading-skill/pyproject.toml)
- [README.md](../resources/upstream/color-grading-skill/README.md)
- [SECURITY.md](../resources/upstream/color-grading-skill/SECURITY.md)
- [src/color_grading/__init__.py](../resources/upstream/color-grading-skill/src/color_grading/__init__.py)
- [src/color_grading/adapter.py](../resources/upstream/color-grading-skill/src/color_grading/adapter.py)
- [src/color_grading/canonical.py](../resources/upstream/color-grading-skill/src/color_grading/canonical.py)
- [src/color_grading/cli.py](../resources/upstream/color-grading-skill/src/color_grading/cli.py)
- [src/color_grading/contract.py](../resources/upstream/color-grading-skill/src/color_grading/contract.py)
- [src/color_grading/doctor.py](../resources/upstream/color-grading-skill/src/color_grading/doctor.py)
- [src/color_grading/errors.py](../resources/upstream/color-grading-skill/src/color_grading/errors.py)
- [src/color_grading/executor.py](../resources/upstream/color-grading-skill/src/color_grading/executor.py)
- [src/color_grading/graph.py](../resources/upstream/color-grading-skill/src/color_grading/graph.py)
- [src/color_grading/legalize.py](../resources/upstream/color-grading-skill/src/color_grading/legalize.py)
- [src/color_grading/match.py](../resources/upstream/color-grading-skill/src/color_grading/match.py)
- [src/color_grading/model.py](../resources/upstream/color-grading-skill/src/color_grading/model.py)
- [src/color_grading/ocio.py](../resources/upstream/color-grading-skill/src/color_grading/ocio.py)
- [src/color_grading/security.py](../resources/upstream/color-grading-skill/src/color_grading/security.py)

## ffmpeg-skill

剧灵流程见 [ffmpeg-skill](editing-finishing.md#ffmpeg-skill)。

- [docs/contract.md](../resources/upstream/ffmpeg-skill/docs/contract.md)
- [docs/design-decisions.md](../resources/upstream/ffmpeg-skill/docs/design-decisions.md)
- [docs/roadmap.md](../resources/upstream/ffmpeg-skill/docs/roadmap.md)
- [examples/brand.json](../resources/upstream/ffmpeg-skill/examples/brand.json)
- [examples/README.md](../resources/upstream/ffmpeg-skill/examples/README.md)
- [examples/reels-walkthrough.md](../resources/upstream/ffmpeg-skill/examples/reels-walkthrough.md)
- [examples/reels-walkthrough.srt](../resources/upstream/ffmpeg-skill/examples/reels-walkthrough.srt)
- [LICENSE](../resources/upstream/ffmpeg-skill/LICENSE)
- [mcp/server.py](../resources/upstream/ffmpeg-skill/mcp/server.py)
- [package.json](../resources/upstream/ffmpeg-skill/package.json)
- [references/ci-platform-pitfalls.md](../resources/upstream/ffmpeg-skill/references/ci-platform-pitfalls.md)
- [references/devices.md](../resources/upstream/ffmpeg-skill/references/devices.md)
- [references/flags.md](../resources/upstream/ffmpeg-skill/references/flags.md)
- [references/gotchas.md](../resources/upstream/ffmpeg-skill/references/gotchas.md)
- [references/process-pitfalls.md](../resources/upstream/ffmpeg-skill/references/process-pitfalls.md)
- [references/report.md](../resources/upstream/ffmpeg-skill/references/report.md)
- [references/requests.md](../resources/upstream/ffmpeg-skill/references/requests.md)
- [references/scripts.md](../resources/upstream/ffmpeg-skill/references/scripts.md)
- [references/timestamps.md](../resources/upstream/ffmpeg-skill/references/timestamps.md)
- [references/workflow.md](../resources/upstream/ffmpeg-skill/references/workflow.md)
- [scripts/_ass_overlay.py](../resources/upstream/ffmpeg-skill/scripts/_ass_overlay.py)
- [scripts/_common/__init__.py](../resources/upstream/ffmpeg-skill/scripts/_common/__init__.py)
- [scripts/_common/alpha.py](../resources/upstream/ffmpeg-skill/scripts/_common/alpha.py)
- [scripts/_common/asr.py](../resources/upstream/ffmpeg-skill/scripts/_common/asr.py)
- [scripts/_common/color.py](../resources/upstream/ffmpeg-skill/scripts/_common/color.py)
- [scripts/_common/decision.py](../resources/upstream/ffmpeg-skill/scripts/_common/decision.py)
- [scripts/_common/drawtext.py](../resources/upstream/ffmpeg-skill/scripts/_common/drawtext.py)
- [scripts/_common/emit.py](../resources/upstream/ffmpeg-skill/scripts/_common/emit.py)
- [scripts/_common/emoji.py](../resources/upstream/ffmpeg-skill/scripts/_common/emoji.py)
- [scripts/_common/fonts.py](../resources/upstream/ffmpeg-skill/scripts/_common/fonts.py)
- [scripts/_common/probe.py](../resources/upstream/ffmpeg-skill/scripts/_common/probe.py)
- [scripts/_common/runner.py](../resources/upstream/ffmpeg-skill/scripts/_common/runner.py)
- [scripts/_common/text.py](../resources/upstream/ffmpeg-skill/scripts/_common/text.py)
- [scripts/_common/timeline.py](../resources/upstream/ffmpeg-skill/scripts/_common/timeline.py)
- [scripts/_common/wrap.py](../resources/upstream/ffmpeg-skill/scripts/_common/wrap.py)
- [scripts/_contract.py](../resources/upstream/ffmpeg-skill/scripts/_contract.py)
- [scripts/_platforms.py](../resources/upstream/ffmpeg-skill/scripts/_platforms.py)
- [scripts/_review.html](../resources/upstream/ffmpeg-skill/scripts/_review.html)
- [scripts/_review.py](../resources/upstream/ffmpeg-skill/scripts/_review.py)
- [scripts/_smartcut.py](../resources/upstream/ffmpeg-skill/scripts/_smartcut.py)
- [scripts/audio.py](../resources/upstream/ffmpeg-skill/scripts/audio.py)
- [scripts/background.py](../resources/upstream/ffmpeg-skill/scripts/background.py)
- [scripts/batch.py](../resources/upstream/ffmpeg-skill/scripts/batch.py)
- [scripts/broll.py](../resources/upstream/ffmpeg-skill/scripts/broll.py)
- [scripts/caption.py](../resources/upstream/ffmpeg-skill/scripts/caption.py)
- [scripts/check.py](../resources/upstream/ffmpeg-skill/scripts/check.py)
- [scripts/color.py](../resources/upstream/ffmpeg-skill/scripts/color.py)
- [scripts/crop.py](../resources/upstream/ffmpeg-skill/scripts/crop.py)
- [scripts/cropdetect.py](../resources/upstream/ffmpeg-skill/scripts/cropdetect.py)
- [scripts/cut.py](../resources/upstream/ffmpeg-skill/scripts/cut.py)
- [scripts/deinterlace.py](../resources/upstream/ffmpeg-skill/scripts/deinterlace.py)
- [scripts/denoise.py](../resources/upstream/ffmpeg-skill/scripts/denoise.py)
- [scripts/export.py](../resources/upstream/ffmpeg-skill/scripts/export.py)
- [scripts/fit.py](../resources/upstream/ffmpeg-skill/scripts/fit.py)
- [scripts/freeze.py](../resources/upstream/ffmpeg-skill/scripts/freeze.py)
- [scripts/graphics.py](../resources/upstream/ffmpeg-skill/scripts/graphics.py)
- [scripts/grid.py](../resources/upstream/ffmpeg-skill/scripts/grid.py)
- [scripts/insert.py](../resources/upstream/ffmpeg-skill/scripts/insert.py)
- [scripts/join.py](../resources/upstream/ffmpeg-skill/scripts/join.py)
- [scripts/look.py](../resources/upstream/ffmpeg-skill/scripts/look.py)
- [scripts/loop.py](../resources/upstream/ffmpeg-skill/scripts/loop.py)
- [scripts/loudness.py](../resources/upstream/ffmpeg-skill/scripts/loudness.py)
- [scripts/metadata.py](../resources/upstream/ffmpeg-skill/scripts/metadata.py)
- [scripts/multicam.py](../resources/upstream/ffmpeg-skill/scripts/multicam.py)
- [scripts/overlay.py](../resources/upstream/ffmpeg-skill/scripts/overlay.py)
- [scripts/pad.py](../resources/upstream/ffmpeg-skill/scripts/pad.py)
- [scripts/probe.py](../resources/upstream/ffmpeg-skill/scripts/probe.py)
- [scripts/proxy.py](../resources/upstream/ffmpeg-skill/scripts/proxy.py)
- [scripts/redact.py](../resources/upstream/ffmpeg-skill/scripts/redact.py)
- [scripts/render.py](../resources/upstream/ffmpeg-skill/scripts/render.py)
- [scripts/report.py](../resources/upstream/ffmpeg-skill/scripts/report.py)
- [scripts/reverse.py](../resources/upstream/ffmpeg-skill/scripts/reverse.py)
- [scripts/scenes.py](../resources/upstream/ffmpeg-skill/scripts/scenes.py)
- [scripts/sequence.py](../resources/upstream/ffmpeg-skill/scripts/sequence.py)
- [scripts/silence.py](../resources/upstream/ffmpeg-skill/scripts/silence.py)
- [scripts/speedramp.py](../resources/upstream/ffmpeg-skill/scripts/speedramp.py)
- [scripts/sphere.py](../resources/upstream/ffmpeg-skill/scripts/sphere.py)
- [scripts/stabilize.py](../resources/upstream/ffmpeg-skill/scripts/stabilize.py)
- [scripts/straighten.py](../resources/upstream/ffmpeg-skill/scripts/straighten.py)
- [scripts/sync.py](../resources/upstream/ffmpeg-skill/scripts/sync.py)
- [scripts/verify.py](../resources/upstream/ffmpeg-skill/scripts/verify.py)
- [scripts/waveform.py](../resources/upstream/ffmpeg-skill/scripts/waveform.py)
- [templates/audiogram.json](../resources/upstream/ffmpeg-skill/templates/audiogram.json)
- [templates/facebook.json](../resources/upstream/ffmpeg-skill/templates/facebook.json)
- [templates/linkedin.json](../resources/upstream/ffmpeg-skill/templates/linkedin.json)
- [templates/podcast.json](../resources/upstream/ffmpeg-skill/templates/podcast.json)
- [templates/reels.json](../resources/upstream/ffmpeg-skill/templates/reels.json)
- [templates/shorts.json](../resources/upstream/ffmpeg-skill/templates/shorts.json)
- [templates/tiktok.json](../resources/upstream/ffmpeg-skill/templates/tiktok.json)
- [templates/x.json](../resources/upstream/ffmpeg-skill/templates/x.json)
- [templates/youtube-shorts.json](../resources/upstream/ffmpeg-skill/templates/youtube-shorts.json)
- [templates/youtube.json](../resources/upstream/ffmpeg-skill/templates/youtube.json)

## media-analysis

剧灵流程见 [media-analysis](editing-craft.md#media-analysis)。

- [CHANGELOG.md](../resources/upstream/media-analysis-skill/CHANGELOG.md)
- [contract/contract.json](../resources/upstream/media-analysis-skill/contract/contract.json)
- [contract/generate.py](../resources/upstream/media-analysis-skill/contract/generate.py)
- [docs/architecture.md](../resources/upstream/media-analysis-skill/docs/architecture.md)
- [docs/decisions.md](../resources/upstream/media-analysis-skill/docs/decisions.md)
- [docs/observation.md](../resources/upstream/media-analysis-skill/docs/observation.md)
- [docs/security.md](../resources/upstream/media-analysis-skill/docs/security.md)
- [docs/testing.md](../resources/upstream/media-analysis-skill/docs/testing.md)
- [docs/tools.md](../resources/upstream/media-analysis-skill/docs/tools.md)
- [ECOSYSTEM_ROADMAP.md](../resources/upstream/media-analysis-skill/ECOSYSTEM_ROADMAP.md)
- [LICENSE](../resources/upstream/media-analysis-skill/LICENSE)
- [pyproject.toml](../resources/upstream/media-analysis-skill/pyproject.toml)
- [README.md](../resources/upstream/media-analysis-skill/README.md)
- [src/media_analysis/__init__.py](../resources/upstream/media-analysis-skill/src/media_analysis/__init__.py)
- [src/media_analysis/analyzers/__init__.py](../resources/upstream/media-analysis-skill/src/media_analysis/analyzers/__init__.py)
- [src/media_analysis/analyzers/base.py](../resources/upstream/media-analysis-skill/src/media_analysis/analyzers/base.py)
- [src/media_analysis/analyzers/burnin.py](../resources/upstream/media-analysis-skill/src/media_analysis/analyzers/burnin.py)
- [src/media_analysis/analyzers/events.py](../resources/upstream/media-analysis-skill/src/media_analysis/analyzers/events.py)
- [src/media_analysis/analyzers/integrity.py](../resources/upstream/media-analysis-skill/src/media_analysis/analyzers/integrity.py)
- [src/media_analysis/analyzers/loudness.py](../resources/upstream/media-analysis-skill/src/media_analysis/analyzers/loudness.py)
- [src/media_analysis/analyzers/noise.py](../resources/upstream/media-analysis-skill/src/media_analysis/analyzers/noise.py)
- [src/media_analysis/analyzers/picture.py](../resources/upstream/media-analysis-skill/src/media_analysis/analyzers/picture.py)
- [src/media_analysis/analyzers/probe.py](../resources/upstream/media-analysis-skill/src/media_analysis/analyzers/probe.py)
- [src/media_analysis/analyzers/scenes.py](../resources/upstream/media-analysis-skill/src/media_analysis/analyzers/scenes.py)
- [src/media_analysis/analyzers/signals.py](../resources/upstream/media-analysis-skill/src/media_analysis/analyzers/signals.py)
- [src/media_analysis/analyzers/silence.py](../resources/upstream/media-analysis-skill/src/media_analysis/analyzers/silence.py)
- [src/media_analysis/analyzers/style.py](../resources/upstream/media-analysis-skill/src/media_analysis/analyzers/style.py)
- [src/media_analysis/analyzers/timing.py](../resources/upstream/media-analysis-skill/src/media_analysis/analyzers/timing.py)
- [src/media_analysis/analyzers/vad.py](../resources/upstream/media-analysis-skill/src/media_analysis/analyzers/vad.py)
- [src/media_analysis/budget.py](../resources/upstream/media-analysis-skill/src/media_analysis/budget.py)
- [src/media_analysis/cache.py](../resources/upstream/media-analysis-skill/src/media_analysis/cache.py)
- [src/media_analysis/canonical.py](../resources/upstream/media-analysis-skill/src/media_analysis/canonical.py)
- [src/media_analysis/capabilities.py](../resources/upstream/media-analysis-skill/src/media_analysis/capabilities.py)
- [src/media_analysis/cli.py](../resources/upstream/media-analysis-skill/src/media_analysis/cli.py)
- [src/media_analysis/conformance.py](../resources/upstream/media-analysis-skill/src/media_analysis/conformance.py)
- [src/media_analysis/contract.py](../resources/upstream/media-analysis-skill/src/media_analysis/contract.py)
- [src/media_analysis/contract_check.py](../resources/upstream/media-analysis-skill/src/media_analysis/contract_check.py)
- [src/media_analysis/engine.py](../resources/upstream/media-analysis-skill/src/media_analysis/engine.py)
- [src/media_analysis/errors.py](../resources/upstream/media-analysis-skill/src/media_analysis/errors.py)
- [src/media_analysis/highlights.py](../resources/upstream/media-analysis-skill/src/media_analysis/highlights.py)
- [src/media_analysis/library.py](../resources/upstream/media-analysis-skill/src/media_analysis/library.py)
- [src/media_analysis/models/silero_vad.LICENSE](../resources/upstream/media-analysis-skill/src/media_analysis/models/silero_vad.LICENSE)
- [src/media_analysis/models/silero_vad_16k_op15.onnx](../resources/upstream/media-analysis-skill/src/media_analysis/models/silero_vad_16k_op15.onnx)
- [src/media_analysis/models/yamnet.LICENSE](../resources/upstream/media-analysis-skill/src/media_analysis/models/yamnet.LICENSE)
- [src/media_analysis/models/yamnet_patches.onnx](../resources/upstream/media-analysis-skill/src/media_analysis/models/yamnet_patches.onnx)
- [src/media_analysis/packets.py](../resources/upstream/media-analysis-skill/src/media_analysis/packets.py)
- [src/media_analysis/probe.py](../resources/upstream/media-analysis-skill/src/media_analysis/probe.py)
- [src/media_analysis/registry.py](../resources/upstream/media-analysis-skill/src/media_analysis/registry.py)
- [src/media_analysis/runner.py](../resources/upstream/media-analysis-skill/src/media_analysis/runner.py)
- [src/media_analysis/schemas.py](../resources/upstream/media-analysis-skill/src/media_analysis/schemas.py)
- [src/media_analysis/security.py](../resources/upstream/media-analysis-skill/src/media_analysis/security.py)
- [src/media_analysis/timebase.py](../resources/upstream/media-analysis-skill/src/media_analysis/timebase.py)
- [src/media_analysis/verify.py](../resources/upstream/media-analysis-skill/src/media_analysis/verify.py)
- [STATE.md](../resources/upstream/media-analysis-skill/STATE.md)
