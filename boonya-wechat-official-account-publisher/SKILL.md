---
name: wechat-official-account-publisher
description: 编写并发布微信公众号文章。当用户要求写公众号文章、日更 AI 行业文章、生成公众号封面/配图、把文章排版后发布到微信公众平台、创建草稿、查询发布状态，或排查微信 API 报 40164/40001/42001 等错误时使用本技能。
agent_created: true
---

# 微信公众号文章自动编写与发布

## Overview

把「选题 → 写稿 → 配图 → 排版 → 上传素材 → 建草稿 → 发布 → 查状态」串成一条可复用流水线。写稿和配图由 WorkBuddy 完成，发布环节调用微信公众平台官方 API，全部通过 `scripts/wechat_publish.py` 执行，避免在对话里反复手写 HTTP 请求。

## When to Use

- 用户要求写一篇微信公众号文章（尤其是 AI 行业日更、约 2000–2600 字）
- 用户要求给文章生成封面图/配图并排版
- 用户要求「发布到公众号」「建草稿」「定时发布」
- 用户遇到微信 API 报错（40164 IP 白名单、40001 凭据无效、42001 token 过期等）

## Workflow Decision Tree

- 只写稿、不发布 → 执行 Step 1–3
- 写稿 + 配图 + 排版 → 执行 Step 1–4
- 已有 HTML，只要发布 → 执行 Step 5–6
- 发布失败 → 看 Step 7 与 `references/wechat_api.md`

## Step 1: 确认输入

向用户确认（缺失时按默认值执行，不要反复追问）：

| 项 | 默认值 | 说明 |
|---|---|---|
| 主题/选题 | 用户指定，未指定则选近期 AI 行业热点 | 需给出具体事件或趋势 |
| 字数 | 2000–2600 字 | 中文字符数 |
| 风格 | 朋友聊天式、通俗、不堆术语 | 见 `references/article_style.md` |
| 作者署名 | 用户偏好署名 | 写入 `author` 字段 |
| 凭据文件 | `credential.json` | 内含 appid / appsecret，禁止硬编码 |
| 发布方式 | 先建草稿，确认后再发布 | 直接发布仅在用户明确要求时使用 |

## Step 2: 写稿

- 按 `assets/article_template.md` 的结构起稿：钩子开头 → 背景 → 3–5 个小节 → 结尾互动。
- 遵守 `references/article_style.md` 的口吻与结构规则；每段控制在 3–5 行，多用短句。
- 涉及数据、模型版本、政策时先联网核实，不写无法验证的具体数字。
- 产出 Markdown 草稿供用户确认；用户确认后再排版。

## Step 3: 生成图片

- 用 ImageGen 生成 1 张封面图（建议 900×383，约 2.35:1）和 2–3 张正文配图。
- 封面图要留出放标题的空间，避免文字被压缩；配图与小节内容对应。
- 图片保存到工作目录，文件名用 ASCII（如 `cover.png`、`img1.png`），避免微信 multipart 上传的中文文件名编码问题。

## Step 4: 排版成 HTML

- 优先用 `wenyan-cli`（若已安装）把 Markdown 转成微信内联样式 HTML；否则手写简洁 HTML。
- 微信正文**不支持外部 CSS/JS**：所有样式写进 `style` 属性，不能用 `<style>` 标签、`class`、外链字体。
- 正文图片的 `src` 先写本地文件名，发布脚本会自动替换为微信返回的图片 URL。
- 准备好发布配置 `article.json`（字段说明见 `references/wechat_api.md`），保存到工作目录。

## Step 5: 预检（dry-run）

```bash
python scripts/wechat_publish.py dry-run --config article.json --credential credential.json
```

预检只校验文件、字段长度和发布计划，不联网。有任何报错先修好再继续。

## Step 6: 发布

先建草稿：

```bash
python scripts/wechat_publish.py publish --config article.json --credential credential.json --draft-only
```

用户确认草稿无误后正式发布：

```bash
python scripts/wechat_publish.py publish --config article.json --credential credential.json
```

脚本内部顺序固定：获取access_token → 上传正文图片换 URL → 上传封面取 `thumb_media_id` → `draft/add` → `freepublish/submit`。token 带 7200 秒本地缓存，避免频繁请求触发限流。

查询发布结果：

```bash
python scripts/wechat_publish.py status --publish-id <publish_id> --credential credential.json
```

> 正式发布是不可撤回的对外动作。必须先把草稿链接/预览给用户确认，得到明确同意后才去掉 `--draft-only`。

## Step 7: 定时日更

用户要求每天固定时间自动发布时，用 `automation_update` 创建定时任务：

- `scheduleType`: `recurring`
- `rrule`: `FREQ=DAILY;BYHOUR=23;BYMINUTE=0;BYSECOND=0`
- `prompt`: 只描述任务本身（选题、写稿、配图、建草稿/发布），不写时间和工作目录
- 默认只建草稿；若用户明确要求自动发布，再在 prompt 中说明直接发布

## Step 8: 错误排查

| 错误码 | 含义 | 处理 |
|---|---|---|
| 40164 | 调用方 IP 不在白名单 | 查当前公网 IP，到公众号后台「开发管理 → IP白名单」添加；脚本可用 `--force` 强制刷新 token 验证 |
| 40001 | appsecret 错误或 token 无效 | 核对 `credential.json`，确认是公众号（非小程序）的 AppID/AppSecret |
| 42001 | access_token 超时 | 脚本会自动刷新；仍失败则删掉 `.wechat_access_token.json` 后重试 |
| 40007 | 无效的 media_id | 重新上传封面素材，不要复用过期素材 |
| 45009 | 接口调用超过限额 | 等待配额恢复，减少 token 刷新次数 |

完整错误码、接口参数和字段限制见 `references/wechat_api.md`。

## Resources

### scripts/
- `wechat_publish.py` — 全部微信 API 操作，仅依赖 Python 标准库。子命令：`token`、`upload-image`、`upload-cover`、`draft`、`publish`、`status`、`dry-run`。

### references/
- `wechat_api.md` — 接口 URL、请求体、字段限制、错误码、IP 白名单排查、`article.json` 格式。
- `article_style.md` — 写稿口吻、结构、长度与排版规则。

### assets/
- `article_template.md` — 文章骨架模板，起稿时复制并填充。
