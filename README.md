# Boonya-Skills

个人 skill 源码仓库。目录名统一以 `boonya-` 开头，源码集中维护在本目录，通过目录链接接入 WorkBuddy 的用户级 skill 目录供调用。

## 技能清单

| 目录 | 类型 | 说明 |
|---|---|---|
| `boonya-weather-query` | 对话技能 | 按城市查询天气与预报。**当前为演示数据，非真实气象数据**，接入真实 API 时改 `scripts/query_weather.py` 的 `_lookup()` |
| `boonya-wechat-official-account-publisher` | 对话技能 | 微信公众号文章的编写、配图、排版与发布，含 40164/40001/42001 等错误排查 |
| `boonya-ffmpeg-media-toolkit` | 对话技能 | 基于 ffmpeg/ffprobe 的图片、音视频处理（转视频、合成、字幕烧录、裁剪、GIF 等） |
| `boonya-word-caption-tools` | Word 加载项 | Word 题注与交叉引用工具，非对话技能。三个快捷键（Alt+Shift+C/U/R）保证图表序号和引用不错乱 |

前三个是对话技能，各有 `SKILL.md`；第四个是 Word 模板加载项，详见其目录下的 `README.md`。

## 命名规范

- 所有技能目录一律以 `boonya-` 前缀命名。
- 对话技能必须包含 `SKILL.md`，且 frontmatter 中要有 `name` 和 `description` 字段。

## 加载机制

对话技能通过 Windows 目录联接（Junction）接入 WorkBuddy，源码只在本仓库维护一份：

```
C:\Users\Lenovo\.workbuddy\skills\<技能名>  ->  E:\AI\skills\boonya-<技能名>
```

当前链接：`weather-query`、`wechat-official-account-publisher`、`ffmpeg-media-toolkit`。

维护要点：

- 链接指向源目录，因此**直接改本仓库的源码即可生效**，无需改动链接。
- 若重命名了源目录，链接会失效，需先删除旧链接再重建：
  1. Bash 删除失效链接：`rm /c/Users/Lenovo/.workbuddy/skills/<技能名>`
  2. PowerShell 重建：`New-Item -ItemType Junction -Path C:\Users\Lenovo\.workbuddy\skills\<技能名> -Value E:\AI\skills\boonya-<技能名>`
- 新建 skill 后也要执行第 2 步接入，否则 WorkBuddy 无法加载。
- 会话的可用技能列表在启动时注入，**新接入的 skill 需重新打开会话**才会出现在列表中。

> 注意：三个对话技能的 `SKILL.md` 中 `name:` 字段仍是未加前缀的旧名称（如 `wechat-official-account-publisher`），与目录名不一致。这不影响加载和使用。

## 编码约定

Windows 环境下脚本输出中文 JSON 需注意编码：GBK 终端按 UTF-8 解读会产生乱码。推荐做法见 `boonya-weather-query/scripts/query_weather.py` 的 `_dumps()`——按 `sys.stdout.encoding` 自适应，UTF-8 环境保留中文，GBK 环境转为 `\uXXXX` 转义（JSON 解析后仍是正确中文）。

## 其它

- Word 加载项模板部署位置：`C:\Users\Lenovo\AppData\Roaming\Microsoft\Word\STARTUP\CaptionTools.dotm`
- 修改 `boonya-word-caption-tools/src/modCaption.bas` 后需运行 `scripts/build.ps1` 重新生成并部署，然后重启 Word。

## 互联网AI 技能收藏

- claude skills: https://github.com/anthropics/skills