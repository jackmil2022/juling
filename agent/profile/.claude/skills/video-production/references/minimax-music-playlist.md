# MiniMax 个性化播放列表

用听歌历史、用户描述和生成反馈建立音乐口味档案，再做主题推荐或生成多首原创歌曲和专辑封面。只请求推荐或档案时，在相应步骤交付结果。交互、计划、曲目介绍和反馈均使用用户的语言，提交给 `mmx` 的生成提示使用英文。

## 收集偏好

按用户提供或同意使用的来源收集数据。可直接采用用户对曲风、情绪、艺人或听歌场景的描述。

| 来源 | 数据 |
|---|---|
| Spotify | 用户提供[隐私设置](https://www.spotify.com/account/privacy/)导出的 `Streaming_History_Audio_*.json`，也可从其提供的 ZIP 中读取同名文件 |
| Apple Music | 在 macOS 上通过 `osascript` 查询 `Music.app`，获取曲目、艺人、专辑、流派和播放次数 |
| 手动描述 | 用户直接给出喜好、常听曲目、场景或歌单名称 |

Spotify 提取 `master_metadata_track_name`、`master_metadata_album_artist_name`、`master_metadata_album_album_name`、`ms_played`、`ts`。忽略 `ms_played < 30000` 的记录，按播放次数或有效时长加权。忽略 `ip_addr` 等非必要个人信息，向用户展示汇总。需要临时分析时可用 Python 标准库读取 ZIP 和 JSON。

## 建立口味档案

1. 聚合流派、情绪、人声、节奏、语言分布和常听艺人。优先使用用户提供的标签。缺少流派时，用[艺人流派表](../data/artist_genre_map.json)补充。只使用条目实际包含的字段。
2. 本地映射缺失时，可按用户授权查询 MusicBrainz。用 URL 编码后的艺人名查询 `https://musicbrainz.org/ws/2/artist/?query=artist:<name>&fmt=json`，速率不超过每秒 1 次。缓存匹配结果，无结果则跳过。
3. 在输出根目录 `$HOME/Music/minimax-gen/`（或用户指定目录）下保存 `artist_cache.json` 和 `taste_profile.json`，以复用结果。口味档案 7 天内可复用，用户要求重新扫描时重建。旧档案含有反馈时将其合并到新档案。
4. 用简短统计展示数据来源及条目数、主要流派和情绪、人声偏好和常听艺人。信息充分或用户已提供明确配置时继续，用户要求可先修正档案。

## 设计主题与曲目

用户已经给出主题时直接使用，否则问一个主题或场景，例如深夜放松、通勤提神、雨天独处，也可按口味随机选题。默认 5 首，按档案权重搭配曲风并保留变化。仅需要主题建议时在此结束。

生成前展示计划，标明每首曲目的流派、情绪、人声或器乐、歌词语言和简短描述。已明确要求生成且主题已选定时，展示后执行。歌词语言优先听从用户；未指定时根据曲风选择，例如 K-pop 用韩语，J-pop 用日语，华语流行用中文，西方流行、爵士或摇滚用英语，拉丁流行或巴萨诺瓦可用西班牙语或葡萄牙语。器乐曲目无歌词。

## 生成歌曲和封面

先读[音乐创作](minimax-music-gen.md)，沿用其 `mmx` 准备条件、生成参数和失败恢复规则。默认每套歌单保存到 `$HOME/Music/minimax-gen/playlists/<歌单名>/`，预先创建目录。按 `01_<短名称>.mp3` 等编号命名，保留其他批次的文件。

- 使用 `mmx music generate`。人声使用 `--lyrics-optimizer`，器乐使用 `--instrumental`。有授权且供应商配额允许时并行执行，最多 5 首同时生成，各自写入不同文件。单首失败时按失败原因判断是否补跑，其余照常交付。
- 封面可与歌曲并行生成。封面体现主题和主导情绪，正方形，提示词中不加标题或文字。选择明确的输出文件名，示例如下。

```powershell
mmx image generate --model MiniMax-H3-Image --prompt "<英文封面提示>" --aspect-ratio 1:1 --output-format png --out "$HOME/Music/minimax-gen/playlists/<歌单名>/cover.png" --quiet --non-interactive
```

## 保存、回放与反馈

确认歌曲可用后，在当前歌单目录写 `playlist.json`。`song_count` 按成功生成的曲目计数。记录实际文件名，封面缺失时将 `cover` 设为 `null`。

```json
{
  "name": "深夜放松",
  "theme": "深夜放松",
  "created_at": "2026-04-11T22:00:00",
  "song_count": 1,
  "cover": "cover.png",
  "songs": [
    {"index": 1, "filename": "01_rnb_midnight.mp3", "prompt": "...", "rating": null}
  ]
}
```

交付曲目和封面路径。按[音乐创作指南](minimax-music-gen.md#试听重做与故障恢复)选择播放器，只按当前歌单清单播放。回放历史歌单时列出可选歌单，读取用户指定的 `playlist.json`。用户给出评价后，记录单曲评分并在档案中更新曲风和提示偏好。
