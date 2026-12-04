# GIF 贴纸制作

将用户提供的人物、宠物、物体或徽标照片做成 4 张 Funko Pop / Pop Mart 盲盒风格的动态贴纸。统一使用大头小身的 3D 公仔、白底柔光和底部黑字白描边字幕。

## 准备

- 确认 `python` 可运行，已在使用的环境安装 [Python 依赖](gif-sticker-requirements.txt)，`ffmpeg` 可从 `PATH` 调用。为运行环境配置 `MINIMAX_API_KEY` 和对应地区的 `MINIMAX_API_BASE`。中国大陆用 `https://api.minimaxi.com/v1`，国际站用 `https://api.minimax.io/v1`。
- 路径示例从项目根目录执行。输出目录由用户指定，未指定时用 `output/`。如果目标文件已存在，选用新目录保留原产物。
- 用户未选字幕时，询问使用默认字幕还是自定义。默认按对话语言取用[字幕表](gif-sticker-captions.md)。自定义收集 4 条短字幕，按含义编排动作。字幕保持同一种语言，专名和用户原文照录。

## 生成并交付

1. 按用户照片识别主体。参考[静态图提示词模板](../assets/image-prompt-template.txt)，为 4 张贴纸分别填写 `{action}` 和 `{caption}`，将发给模型的提示词写成英文，字幕原样保留。图片为正方形，字幕与主体留出间距。人物照片才使用 `--subject-ref`，该参数调用 `type=character`。宠物、物体或徽标用文本描述保留外观特征。
2. 为每张贴纸执行图片生成。4 个任务相互独立，可按供应商并发限制并行。示例展示首张人物贴纸，其他文件名使用 `sticker_laugh`、`sticker_cry`、`sticker_love`。

   ```powershell
   python .claude/skills/generate-assets/scripts/minimax_image.py "<完整提示词>" --ratio 1:1 --subject-ref "<人物照片路径>" -o output/sticker_hi.png
   ```

3. 按[图生视频提示词模板](../assets/video-prompt-template.txt)填写 `{action}` 并写成英文提示词。动作在 6 秒内完成并能循环，白底静止、主体居中，字幕始终清晰。每张静态图可独立制作动画，保留已成功的文件，续跑缺失项。

   ```powershell
   python .claude/skills/generate-assets/scripts/minimax_video.py "<完整提示词>" --image output/sticker_hi.png -o output/sticker_hi.mp4
   ```

4. 将 MP4 转成同目录、同名的 GIF。检查每张贴纸可播放，动作及字幕符合对应项。

   ```powershell
   python .claude/skills/generate-assets/scripts/convert_mp4_to_gif.py output/sticker_hi.mp4 output/sticker_laugh.mp4 output/sticker_cry.mp4 output/sticker_love.mp4
   ```

5. 先报告生成结果，再将实际生成的 GIF 路径放入 `<deliver_assets>`。交付块后结束回复。

   ```xml
   <deliver_assets>
   <item><path>output/sticker_hi.gif</path></item>
   <item><path>output/sticker_laugh.gif</path></item>
   <item><path>output/sticker_cry.gif</path></item>
   <item><path>output/sticker_love.gif</path></item>
   </deliver_assets>
   ```
