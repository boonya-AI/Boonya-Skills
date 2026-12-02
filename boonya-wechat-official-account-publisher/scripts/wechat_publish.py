#!/usr/bin/env python3
"""微信公众号文章发布工具（仅依赖 Python 标准库）。

子命令:
  token        获取/刷新 access_token
  upload-image 上传正文图片，返回可插入正文的 URL
  upload-cover 上传封面为永久图片素材，返回 thumb_media_id
  draft        仅创建草稿
  publish      完整发布流程（可选 --draft-only）
  status       查询发布状态
  dry-run      本地预检，不联网
"""

from __future__ import annotations

import argparse
import json
import mimetypes
import re
import sys
import time
import uuid
from pathlib import Path
from urllib import parse, request
from urllib.error import HTTPError, URLError

API_BASE = "https://api.weixin.qq.com/cgi-bin"
TOKEN_CACHE = ".wechat_access_token.json"

ERROR_HINTS = {
    40001: "AppSecret 错误或 access_token 无效，核对 credential.json",
    40007: "无效的 media_id，重新上传封面素材",
    40013: "AppID 无效，确认使用的是公众号的 AppID",
    40164: "调用方 IP 不在白名单：到公众号后台 开发管理 → IP白名单 添加当前公网 IP",
    42001: "access_token 已超时，删除 token 缓存后重试",
    45009: "接口调用超过限额，稍后重试并减少 token 刷新",
    48001: "接口未授权，确认公众号类型与接口权限",
}


class WeChatError(Exception):
    def __init__(self, code: int, message: str):
        super().__init__(f"微信接口错误 {code}: {message}" + (f"\n提示: {ERROR_HINTS[code]}" if code in ERROR_HINTS else ""))
        self.code = code
        self.message = message


def _decode(resp) -> dict:
    raw = resp.read().decode("utf-8", errors="replace")
    try:
        data = json.loads(raw)
    except json.JSONDecodeError as exc:
        raise RuntimeError(f"接口返回非 JSON: {raw[:300]}") from exc
    code = data.get("errcode", 0)
    if code:
        raise WeChatError(code, data.get("errmsg", ""))
    return data


def _http_get(url: str) -> dict:
    try:
        with request.urlopen(url, timeout=30) as resp:
            return _decode(resp)
    except (HTTPError, URLError) as exc:
        raise RuntimeError(f"GET {url} 失败: {exc}") from exc


def _http_post_json(url: str, payload: dict) -> dict:
    body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
    req = request.Request(
        url,
        data=body,
        headers={"Content-Type": "application/json; charset=utf-8"},
        method="POST",
    )
    try:
        with request.urlopen(req, timeout=60) as resp:
            return _decode(resp)
    except (HTTPError, URLError) as exc:
        raise RuntimeError(f"POST {url} 失败: {exc}") from exc


def _http_post_file(url: str, file_path: Path, field_name: str = "media") -> dict:
    boundary = "----WechatBoundary" + uuid.uuid4().hex
    mime = mimetypes.guess_type(file_path.name)[0] or "application/octet-stream"
    chunks = [
        f"--{boundary}\r\n".encode(),
        f'Content-Disposition: form-data; name="{field_name}"; filename="{file_path.name}"\r\n'.encode("utf-8"),
        f"Content-Type: {mime}\r\n\r\n".encode(),
        file_path.read_bytes(),
        f"\r\n--{boundary}--\r\n".encode(),
    ]
    req = request.Request(
        url,
        data=b"".join(chunks),
        headers={"Content-Type": f"multipart/form-data; boundary={boundary}"},
        method="POST",
    )
    try:
        with request.urlopen(req, timeout=120) as resp:
            return _decode(resp)
    except (HTTPError, URLError) as exc:
        raise RuntimeError(f"上传文件到 {url} 失败: {exc}") from exc


def load_credential(path: str) -> tuple[str, str]:
    cred_path = Path(path)
    if not cred_path.is_file():
        raise RuntimeError(f"找不到凭据文件: {cred_path}")
    data = json.loads(cred_path.read_text(encoding="utf-8"))
    if isinstance(data.get("wechat"), dict):
        data = data["wechat"]
    appid = data.get("appid") or data.get("app_id") or data.get("AppID")
    secret = data.get("appsecret") or data.get("app_secret") or data.get("secret") or data.get("AppSecret")
    if not appid or not secret:
        raise RuntimeError("凭据文件需包含 appid 和 appsecret（也支持 app_id/app_secret）")
    return str(appid), str(secret)


def get_token(appid: str, secret: str, cache_path: str = TOKEN_CACHE, force: bool = False) -> str:
    cache_file = Path(cache_path)
    if not force and cache_file.is_file():
        try:
            cached = json.loads(cache_file.read_text(encoding="utf-8"))
            if cached.get("appid") == appid and cached.get("expires_at", 0) > time.time() + 60:
                return str(cached["access_token"])
        except (json.JSONDecodeError, KeyError):
            pass
    url = (
        f"{API_BASE}/token?grant_type=client_credential"
        f"&appid={parse.quote(appid)}&secret={parse.quote(secret)}"
    )
    data = _http_get(url)
    token = data["access_token"]
    expires_in = int(data.get("expires_in", 7200))
    cache_file.write_text(
        json.dumps(
            {"appid": appid, "access_token": token, "expires_at": time.time() + expires_in},
            ensure_ascii=False,
            indent=2,
        ),
        encoding="utf-8",
    )
    print(f"[token] 已获取新 token，有效期 {expires_in}s")
    return str(token)


def upload_content_image(token: str, image: Path) -> str:
    url = f"{API_BASE}/media/uploadimg?access_token={parse.quote(token)}"
    data = _http_post_file(url, image, "media")
    image_url = data.get("url")
    if not image_url:
        raise RuntimeError(f"上传正文图片未返回 URL: {data}")
    print(f"[image] {image.name} -> {image_url}")
    return str(image_url)


def upload_cover(token: str, cover: Path) -> str:
    url = f"{API_BASE}/material/add_material?access_token={parse.quote(token)}&type=image"
    data = _http_post_file(url, cover, "media")
    media_id = data.get("media_id")
    if not media_id:
        raise RuntimeError(f"上传封面未返回 media_id: {data}")
    print(f"[cover] {cover.name} -> thumb_media_id={media_id}")
    return str(media_id)


def replace_image_urls(html: str, mapping: dict[str, str]) -> str:
    """把 HTML 中 <img src="..."> 的本地文件名替换为微信图片 URL。"""

    def repl(match: re.Match) -> str:
        src = match.group(3)
        key = Path(parse.unquote(src)).name
        if key in mapping:
            return f"{match.group(1)}{match.group(2)}{mapping[key]}{match.group(2)}"
        print(f"[warn] 正文图片 {src} 未提供 URL，保持原样", file=sys.stderr)
        return match.group(0)

    return re.sub(r'(<img\b[^>]*?\bsrc\s*=\s*)(["\'])(.*?)\2', repl, html, flags=re.IGNORECASE | re.DOTALL)


def build_article(config: dict, base_dir: Path, token: str) -> dict:
    content_file = Path(config["content_file"])
    if not content_file.is_absolute():
        content_file = base_dir / content_file
    html = content_file.read_text(encoding="utf-8")

    mapping: dict[str, str] = {}
    for item in config.get("images", []):
        image = Path(item)
        if not image.is_absolute():
            image = base_dir / image
        if not image.is_file():
            raise RuntimeError(f"正文图片不存在: {image}")
        mapping[image.name] = upload_content_image(token, image)
    html = replace_image_urls(html, mapping)

    cover = Path(config["cover"])
    if not cover.is_absolute():
        cover = base_dir / cover
    if not cover.is_file():
        raise RuntimeError(f"封面图不存在: {cover}")
    thumb_media_id = config.get("thumb_media_id") or upload_cover(token, cover)

    return {
        "title": config["title"],
        "author": config.get("author", ""),
        "digest": config.get("digest", ""),
        "content": html,
        "content_source_url": config.get("content_source_url", ""),
        "thumb_media_id": thumb_media_id,
        "need_open_comment": int(config.get("need_open_comment", 0)),
        "only_fans_can_comment": int(config.get("only_fans_can_comment", 0)),
    }


def create_draft(token: str, article: dict) -> str:
    url = f"{API_BASE}/draft/add?access_token={parse.quote(token)}"
    data = _http_post_json(url, {"articles": [article]})
    media_id = data.get("media_id")
    if not media_id:
        raise RuntimeError(f"创建草稿未返回 media_id: {data}")
    print(f"[draft] 草稿已创建 media_id={media_id}")
    return str(media_id)


def submit_publish(token: str, media_id: str) -> str:
    url = f"{API_BASE}/freepublish/submit?access_token={parse.quote(token)}"
    data = _http_post_json(url, {"media_id": media_id})
    publish_id = data.get("publish_id")
    if not publish_id:
        raise RuntimeError(f"提交发布未返回 publish_id: {data}")
    print(f"[publish] 已提交 publish_id={publish_id}")
    return str(publish_id)


def publish_status(token: str, publish_id: str) -> dict:
    url = f"{API_BASE}/freepublish/get?access_token={parse.quote(token)}"
    return _http_post_json(url, {"publish_id": publish_id})


def load_config(path: str) -> tuple[dict, Path]:
    config_path = Path(path)
    if not config_path.is_file():
        raise RuntimeError(f"找不到文章配置: {config_path}")
    return json.loads(config_path.read_text(encoding="utf-8")), config_path.parent


def validate_config(config: dict, base_dir: Path) -> None:
    for field in ("title", "content_file", "cover"):
        if not config.get(field):
            raise RuntimeError(f"article.json 缺少必填字段: {field}")
    if len(str(config["title"])) > 64:
        raise RuntimeError("title 超过 64 字，微信会拒绝，请缩短标题")
    digest = str(config.get("digest", ""))
    if len(digest) > 120:
        raise RuntimeError("digest 超过 120 字，请缩短摘要")
    for field in ("content_file", "cover"):
        target = Path(config[field])
        if not target.is_absolute():
            target = base_dir / target
        if not target.is_file():
            raise RuntimeError(f"{field} 文件不存在: {target}")
    for item in config.get("images", []):
        image = Path(item)
        if not image.is_absolute():
            image = base_dir / image
        if not image.is_file():
            raise RuntimeError(f"正文图片不存在: {image}")


def cmd_dry_run(args: argparse.Namespace) -> None:
    config, base_dir = load_config(args.config)
    load_credential(args.credential)
    validate_config(config, base_dir)
    html_file = Path(config["content_file"])
    if not html_file.is_absolute():
        html_file = base_dir / html_file
    html = html_file.read_text(encoding="utf-8")
    print("预检通过")
    print(f"  标题: {config['title']} ({len(config['title'])} 字)")
    print(f"  正文: {len(html)} 字符, 图片 {len(config.get('images', []))} 张")
    print(f"  封面: {config['cover']}")
    print("  计划: token -> 上传正文图 -> 上传封面 -> draft/add -> freepublish/submit")


def cmd_token(args: argparse.Namespace) -> None:
    appid, secret = load_credential(args.credential)
    print(get_token(appid, secret, args.cache, args.force))


def cmd_upload_image(args: argparse.Namespace) -> None:
    appid, secret = load_credential(args.credential)
    token = get_token(appid, secret, args.cache, args.force)
    print(upload_content_image(token, Path(args.image)))


def cmd_upload_cover(args: argparse.Namespace) -> None:
    appid, secret = load_credential(args.credential)
    token = get_token(appid, secret, args.cache, args.force)
    print(upload_cover(token, Path(args.cover)))


def cmd_draft(args: argparse.Namespace) -> None:
    config, base_dir = load_config(args.config)
    validate_config(config, base_dir)
    appid, secret = load_credential(args.credential)
    token = get_token(appid, secret, args.cache, args.force)
    article = build_article(config, base_dir, token)
    create_draft(token, article)


def cmd_publish(args: argparse.Namespace) -> None:
    config, base_dir = load_config(args.config)
    validate_config(config, base_dir)
    appid, secret = load_credential(args.credential)
    token = get_token(appid, secret, args.cache, args.force)
    article = build_article(config, base_dir, token)
    media_id = create_draft(token, article)
    if args.draft_only:
        print("[publish] --draft-only 已指定，跳过正式发布")
        return
    submit_publish(token, media_id)


def cmd_status(args: argparse.Namespace) -> None:
    appid, secret = load_credential(args.credential)
    token = get_token(appid, secret, args.cache, args.force)
    print(json.dumps(publish_status(token, args.publish_id), ensure_ascii=False, indent=2))


def build_parser() -> argparse.ArgumentParser:
    common = argparse.ArgumentParser(add_help=False)
    common.add_argument("--credential", default="credential.json", help="凭据文件路径")
    common.add_argument("--cache", default=TOKEN_CACHE, help="token 缓存文件")
    common.add_argument("--force", action="store_true", help="强制刷新 access_token")

    parser = argparse.ArgumentParser(description="微信公众号文章发布工具")
    sub = parser.add_subparsers(dest="command", required=True)

    sub.add_parser("token", parents=[common], help="获取 access_token").set_defaults(func=cmd_token)

    p = sub.add_parser("upload-image", parents=[common], help="上传正文图片")
    p.add_argument("--image", required=True)
    p.set_defaults(func=cmd_upload_image)

    p = sub.add_parser("upload-cover", parents=[common], help="上传封面素材")
    p.add_argument("--cover", required=True)
    p.set_defaults(func=cmd_upload_cover)

    p = sub.add_parser("draft", parents=[common], help="仅创建草稿")
    p.add_argument("--config", default="article.json")
    p.set_defaults(func=cmd_draft)

    p = sub.add_parser("publish", parents=[common], help="完整发布流程")
    p.add_argument("--config", default="article.json")
    p.add_argument("--draft-only", action="store_true", help="只建草稿，不正式发布")
    p.set_defaults(func=cmd_publish)

    p = sub.add_parser("status", parents=[common], help="查询发布状态")
    p.add_argument("--publish-id", required=True)
    p.set_defaults(func=cmd_status)

    p = sub.add_parser("dry-run", parents=[common], help="本地预检，不联网")
    p.add_argument("--config", default="article.json")
    p.set_defaults(func=cmd_dry_run)
    return parser


def main() -> int:
    args = build_parser().parse_args()
    try:
        args.func(args)
        return 0
    except (RuntimeError, WeChatError, KeyError, json.JSONDecodeError) as exc:
        print(f"错误: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
