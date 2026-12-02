# 微信公众平台接口参考

## 基础约定

- Base URL: `https://api.weixin.qq.com/cgi-bin`
- 所有请求参数中的 `access_token` 必须 URL 编码。
- 请求/响应均为 JSON（上传素材除外，用 `multipart/form-data`）。
- 成功响应 `errcode` 为 0；失败时 `errcode` 非 0，按错误码处理。
- `access_token` 有效期 7200 秒，脚本缓存在 `.wechat_access_token.json`，过期自动刷新。

## credential.json 格式

```json
{
  "appid": "wx33ebac44672dfb9d",
  "appsecret": "在此填写 AppSecret"
}
```

也支持 `app_id` / `app_secret` / `secret` / `AppID` / `AppSecret` 键名，或嵌套在 `"wechat": {...}` 下。凭据文件不要提交到 Git。

## article.json 格式

| 字段 | 必填 | 说明 |
|---|---|---|
| `title` | 是 | 标题，≤ 64 字 |
| `author` | 否 | 作者名，≤ 8 字较稳妥 |
| `digest` | 否 | 摘要，≤ 120 字；留空微信会自动截取正文 |
| `content_file` | 是 | HTML 正文文件路径（相对 article.json 所在目录） |
| `cover` | 是 | 封面图文件路径（相对 article.json 所在目录），建议 900×383 |
| `images` | 否 | 正文图片路径数组；脚本会上传并把 `<img src="文件名">` 替换为微信 URL |
| `thumb_media_id` | 否 | 已有封面素材 ID；提供时跳过上传封面 |
| `content_source_url` | 否 | 原文链接 |
| `need_open_comment` | 否 | 0/1，是否打开评论 |
| `only_fans_can_comment` | 否 | 0/1，是否仅粉丝可评论 |

示例：

```json
{
  "title": "当 GPT-5.6 需要政府批准：AI 行业从模型竞赛走向规则博弈",
  "author": "小龙虾",
  "digest": "模型越强，规则越重要。",
  "content_file": "article.html",
  "cover": "cover.png",
  "images": ["img1.png", "img2.png"],
  "need_open_comment": 1
}
```

## 接口清单

### 1. 获取 access_token

```
GET /token?grant_type=client_credential&appid=APPID&secret=APPSECRET
```

返回 `access_token`、`expires_in`。

### 2. 上传正文图片（不占素材库配额）

```
POST /media/uploadimg?access_token=TOKEN
Content-Type: multipart/form-data; boundary=...
```

字段名 `media`，返回 `url`，该 URL 可直接写入正文 `<img src>`。

### 3. 上传封面为永久图片素材

```
POST /material/add_material?access_token=TOKEN&type=image
```

字段名 `media`，返回 `media_id` 和 `url`。这个 `media_id` 用作 `thumb_media_id`。

### 4. 新建草稿

```
POST /draft/add?access_token=TOKEN
```

请求体：

```json
{
  "articles": [
    {
      "title": "标题",
      "author": "作者",
      "digest": "摘要",
      "content": "<p>内联样式 HTML</p>",
      "content_source_url": "",
      "thumb_media_id": "封面素材 ID",
      "need_open_comment": 0,
      "only_fans_can_comment": 0
    }
  ]
}
```

返回 `media_id`（草稿素材 ID）。一次最多 8 篇图文。

### 5. 发布草稿

```
POST /freepublish/submit?access_token=TOKEN
Body: {"media_id": "草稿 media_id"}
```

返回 `publish_id`、`msg_id`。**发布后不可撤回**，仅删除图文素材。

### 6. 查询发布状态

```
POST /freepublish/get?access_token=TOKEN
Body: {"publish_id": "发布 ID"}
```

返回 `publish_status`（0 成功，1 发布中，2 发布失败等）、`article_id`、`msg_id`。

## HTML 正文约束

- 不支持外部 CSS、`<style>` 标签、`<script>`、外链字体和 JS。
- 所有样式必须写成内联 `style`，例如 `style="font-size:16px;line-height:1.75;color:#333;"`。
- 图片必须使用微信 `uploadimg` 返回的 URL，外链图片通常会被过滤。
- 建议正文宽度自适应，字号 15–16px，行高 1.75–1.9，段落间距 16–20px。
- 微信会自动清洗部分标签；复杂布局尽量用 `section` + 内联样式。

## 常见错误码

| 错误码 | 含义 | 处理 |
|---|---|---|
| 40001 | AppSecret 错误 / access_token 无效 | 核对凭据；`--force` 刷新 token |
| 40007 | 无效 media_id | 重新上传封面素材 |
| 40013 | 无效 AppID | 确认是公众号 AppID，不是小程序或测试号 |
| 40164 | 调用方 IP 不在白名单 | 见下节 |
| 42001 | access_token 超时 | 删除 `.wechat_access_token.json` 重试 |
| 45009 | 接口调用超过限额 | 等配额恢复；减少 token 刷新 |
| 48001 | API 功能未授权 | 检查公众号类型与接口权限（认证服务号权限更全） |
| 50005 | 草稿标题/封面不合法 | 检查标题长度与封面尺寸 |

## 40164 IP 白名单排查

1. 查当前出站公网 IP：`curl -s https://api.ipify.org` 或 `curl -s ifconfig.me`。
2. 登录 mp.weixin.qq.com → 设置与开发 → 开发管理 → 开发设置 → IP白名单。
3. 添加该 IP（一行一个，支持 IPv4），保存。
4. 用 `python scripts/wechat_publish.py token --credential credential.json --force` 验证。
5. 仍失败时检查是否在代理/VPN 环境：出口 IP 可能变化；把新 IP 再加入白名单。
6. 家庭宽带出口 IP 会变动，日更场景建议固定公网 IP 或部署在有固定 IP 的服务器上。
