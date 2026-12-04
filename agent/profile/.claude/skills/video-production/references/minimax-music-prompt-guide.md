# 音乐生成提示词指南

用具体、生动的英文句子写创作简报。结构化参数可以另行传入；`--prompt` 中交代情绪、场景和声音如何配合。

## 编写顺序

1. 开头写曲风和情绪，按需加速度、年代、地域或混合流派。
2. 人声曲明确音域、音色、咬字、唱法和歌词语言。器乐曲明确无人声，并写出演奏重点和场景。
3. 加入叙事或意象。例如沿海公路的日出、雨后街巷、带一点反抗意味的告白。
4. 选出两三种关键乐器或制作元素，如无品贝斯、罗兹电钢琴、鼓刷和磁带底噪，再由模型补全编曲。

人声示例：`A melancholic yet defiant pop-house track about lighting a torch on a cold night. Let a breathy alto carry the hook above warm synths and a driving four-on-the-floor beat.`

器乐示例：`An uplifting 100 BPM indie folk instrumental that evokes a sunny walk through a small-town market, with fingerpicked acoustic guitar, ukulele strums and light handclaps.`

## 流派、配器与声音

| 类型 | 可选方向 |
|---|---|
| 流行和舞曲 | 流行舞曲、合成器流行、梦幻流行、K-pop、J-pop、华语流行、City Pop、House、Future Bass、EDM |
| 摇滚和另类 | 独立摇滚、流行摇滚、后摇、盯鞋、朋克、金属、另类摇滚 |
| R&B、灵魂与放克 | 新灵魂乐、当代 R&B、福音、放克 |
| 嘻哈 | Trap、Boom Bap、低保真嘻哈、Cloud Rap、Drill、Afrobeats |
| 电子 | 氛围、Techno、鼓打贝斯、Chillwave、蒸汽波、Amapiano |
| 民谣 | 独立民谣、乡村、中国传统、凯尔特民谣 |
| 爵士与布鲁斯 | 柔顺爵士、融合爵士、巴萨诺瓦、布鲁斯、先锋爵士 |
| 古典与配乐 | 管弦乐、电影配乐、史诗、新古典、钢琴独奏 |
| 世界音乐 | 雷鬼、拉丁、华尔兹、探戈、弗拉门戈 |

- **人声**可写柔顺有情绪、耳语转呐喊、气声亲密、福音唱腔的厚实人声、带爵士语调的磁性男中音、长混响的空灵人声，或有节奏冲击力的唱法。
- **弦乐和吉他**可写原声指弹、电吉他重复乐句、无品贝斯、小提琴、大提琴、二胡、古筝或琵琶。
- **键盘和合成器**可写钢琴、电钢琴、铺底音色、主奏音色、琶音器、八音盒或风琴。
- **打击乐**可写鼓刷、电子鼓、808 踩镲、Trap 打击乐、箱鼓或邦戈鼓。
- **管乐与质感**可写萨克斯、小号、长笛、口琴、竹笛、箫，以及黑胶噼啪声、磁带底噪、数字故障音或雨声。

| 节奏感 | BPM |
|---|---|
| 很慢、冥想 | 40–60 |
| 慢板抒情 | 60–80 |
| 中速律动 | 80–110 |
| 轻快、有活力 | 110–130 |
| 快速、有推进感 | 130–160 |
