"""
B站视频总结助手 - 核心逻辑模块

功能：
  - 获取B站视频字幕（含AI智能字幕，需配置Cookie）
  - 通过 B站 AI小结 接口获取内容摘要（备选方案）
  - 调用 DeepSeek API 生成视频总结

Cookie 获取方法（用于获取 AI 字幕）：
  1. 浏览器登录 bilibili.com
  2. F12 开发者工具 → Application → Cookies → bilibili.com
  3. 复制 SESSDATA 的值
"""

import json
import time
import hashlib
import urllib.parse
import re
from functools import reduce

import requests


# =============================================================================
# 常量
# =============================================================================

CONFIG_FILE = "api.txt"

# WBI 签名用的混合 key 映射表（来自 B 站官方）
MIXIN_KEY_ENC_TAB = [
    46, 47, 18, 2, 53, 8, 23, 32, 15, 50, 10, 31, 58, 3, 45, 35,
    27, 43, 5, 49, 33, 9, 42, 19, 29, 28, 14, 39, 12, 38, 41, 13,
    37, 48, 7, 16, 24, 55, 40, 61, 26, 17, 0, 1, 60, 51, 30, 4,
    22, 25, 54, 21, 56, 59, 6, 63, 57, 62, 11, 36, 20, 34, 44, 52,
]

# 当前支持的 B 站语言字幕优先级
SUBTITLE_LANG_PRIORITY = ("zh-CN", "zh-Hans", "zh", "ai-zh", "ai-en")


# =============================================================================
# 配置管理
# =============================================================================

def load_config():
    """从 api.txt 加载全部配置"""
    config = {
        "api_key": "",
        "model": "deepseek-chat",
        "bili_cookie": "",  # B站 SESSDATA
    }
    try:
        with open(CONFIG_FILE, "r", encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                if not line or line.startswith("#") or line.startswith("//"):
                    continue
                for sep in ("=", ":", "："):
                    if sep in line:
                        parts = line.split(sep, 1)
                        key = parts[0].strip().lower()
                        value = parts[1].strip()

                        if ("api" in key or "key" in key) and value.startswith("sk-"):
                            config["api_key"] = value
                        elif "模型" in key or "model" in key:
                            config["model"] = value
                        elif "bili" in key or "cookie" in key or "sess" in key:
                            config["bili_cookie"] = value
                        break
    except FileNotFoundError:
        pass
    return config


def save_config(api_key, model, bili_cookie=""):
    """保存配置到 api.txt"""
    with open(CONFIG_FILE, "w", encoding="utf-8") as f:
        f.write("# B站视频总结助手 配置文件\n")
        f.write(f"api_key={api_key}\n")
        f.write(f"model={model}\n")
        if bili_cookie:
            f.write(f"bili_cookie={bili_cookie}\n")


# =============================================================================
# HTTP 公共
# =============================================================================

def _make_headers(cookie=""):
    headers = {
        "User-Agent": (
            "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
            "AppleWebKit/537.36 (KHTML, like Gecko) "
            "Chrome/120.0.0.0 Safari/537.36"
        ),
        "Referer": "https://www.bilibili.com/",
        "Cache-Control": "no-cache, no-store",
        "Pragma": "no-cache",
    }
    if cookie:
        headers["Cookie"] = f"SESSDATA={cookie}"
    return headers


# =============================================================================
# WBI 签名（用于 B 站需要鉴权的新接口）
# =============================================================================

def _get_mixin_key(orig: str) -> str:
    """根据原始 key 生成混合 key"""
    return reduce(lambda s, i: s + orig[i], MIXIN_KEY_ENC_TAB, "")[:32]


def _enc_wbi(params: dict, img_key: str, sub_key: str) -> dict:
    """给参数字典添加 WBI 签名，返回新 dict（不修改输入）"""
    mixin_key = _get_mixin_key(img_key + sub_key)
    curr_time = round(time.time())
    new_params = dict(params)  # 复制，不修改输入
    new_params["wts"] = curr_time
    new_params = dict(sorted(new_params.items()))
    new_params = {
        k: "".join(ch for ch in str(v) if ch not in "!'()*")
        for k, v in new_params.items()
    }
    query = urllib.parse.urlencode(new_params)
    sign = hashlib.md5((query + mixin_key).encode()).hexdigest()
    new_params["w_rid"] = sign
    return new_params


def _get_wbi_keys(cookie="") -> tuple:
    """从 B 站获取 wbi 密钥对（会缓存，按需刷新）"""
    headers = _make_headers(cookie)
    resp = requests.get(
        "https://api.bilibili.com/x/web-interface/nav",
        headers=headers,
        timeout=15,
    )
    resp.raise_for_status()
    data = resp.json()
    if data.get("code") != 0:
        raise Exception(f"获取 WBI 密钥失败: {data.get('message', '未知错误')}")
    wbi = data["data"]["wbi_img"]
    img_key = wbi["img_url"].rsplit("/", 1)[1].split(".")[0]
    sub_key = wbi["sub_url"].rsplit("/", 1)[1].split(".")[0]
    return img_key, sub_key


# =============================================================================
# B 站内容获取（字幕 / AI 字幕 / AI 小结 / 简介）
# =============================================================================

def _query_player_subtitle(bvid, cid, headers):
    """从 x/player/v2 查询字幕列表并下载首个可用字幕"""
    url = f"https://api.bilibili.com/x/player/v2?bvid={bvid}&cid={cid}&_t={round(time.time() * 1000)}"
    resp = requests.get(url, headers=headers, timeout=15)
    resp.raise_for_status()
    data = resp.json()

    subtitles = data.get("data", {}).get("subtitle", {}).get("subtitles", [])
    sub_url = None
    for sub in subtitles:
        lan = sub.get("lan", "")
        if lan in SUBTITLE_LANG_PRIORITY:
            sub_url = sub["subtitle_url"]
            break
    if not sub_url and subtitles:
        sub_url = subtitles[0]["subtitle_url"]

    if sub_url:
        if sub_url.startswith("//"):
            sub_url = "https:" + sub_url
        # 添加随机参数防止 CDN 返回旧缓存
        separator = "&" if "?" in sub_url else "?"
        sub_url = f"{sub_url}{separator}_t={round(time.time() * 1000)}"
        sub_resp = requests.get(sub_url, headers=headers, timeout=15)
        sub_resp.raise_for_status()
        sub_data = sub_resp.json()
        if "body" in sub_data:
            return "\n".join(item["content"] for item in sub_data["body"])
    return ""


def _query_ai_summary(bvid, cid, headers, cookie=""):
    """
    从 /x/web-interface/view/conclusion/get 获取 AI 字幕片段

    注意：此接口需要 WBI 签名。
    只提取实际的语音识别字幕片段，不依赖 AI 生成的摘要/提纲字段。
    """
    try:
        img_key, sub_key = _get_wbi_keys(cookie)
        params = _enc_wbi({"bvid": bvid, "cid": cid}, img_key, sub_key)

        url = "https://api.bilibili.com/x/web-interface/view/conclusion/get"
        resp = requests.get(url, params=params, headers=headers, timeout=15)
        resp.raise_for_status()
        data = resp.json()

        if data.get("code") != 0:
            return ""

        model_result = data.get("data", {}).get("model_result")
        if not model_result:
            return ""

        lines = []

        # 只提取语音识别字幕片段（part_subtitle），不碰 summary/outline 等 AI 生成字段
        subtitle_segments = model_result.get("subtitle", [])
        for seg in subtitle_segments:
            parts = seg.get("part_subtitle", [])
            for part in parts:
                content = part.get("content", "").strip()
                if content:
                    lines.append(content)

        return "\n".join(lines)
    except Exception:
        return ""


def get_bilibili_content(bvid, cookie=""):
    """
    获取 B 站视频的所有可获取文本内容

    内容来源优先级：
      1. CC 字幕 / AI 字幕（需 Cookie）
      2. AI 小结字幕片段（需 Cookie + WBI 签名）
      3. 视频简介

    返回: dict
        - title: 视频标题
        - subtitle: 字幕文本（来源名称）
        - subtitle_source: 字幕来源描述
        - desc: 视频简介
        - has_subtitle: 是否有字幕类内容
        - has_desc: 是否有有意义的简介
    """
    headers = _make_headers(cookie)

    # ---- Step 1: 获取视频基本信息 ----
    info_url = f"https://api.bilibili.com/x/web-interface/view?bvid={bvid}&_t={round(time.time() * 1000)}"
    resp = requests.get(info_url, headers=headers, timeout=15)
    resp.raise_for_status()
    data = resp.json()

    if data.get("code") != 0:
        raise Exception(f"B站API返回错误: {data.get('message', '未知错误')}")

    video_data = data["data"]
    cid = video_data["cid"]
    title = video_data["title"]
    desc = video_data.get("desc", "").strip()

    # ---- Step 2: 获取字幕（带内容校验和重试）----
    subtitle_text = ""
    subtitle_source = ""

    # 2a. 从播放器 API 获取字幕，校验内容是否匹配标题
    sub_result, sub_ok = _fetch_subtitle_with_retry(bvid, cid, headers, title)
    if sub_result:
        subtitle_text = sub_result
        subtitle_source = "AI智能字幕" if cookie else "CC字幕"

    # 2b. 尝试 AI 小结接口（需 Cookie + WBI 签名）
    # 2b. 尝试 AI 小结接口（需 Cookie + WBI 签名，同样需要内容校验）
    if not subtitle_text and cookie:
        ai_result = _query_ai_summary(bvid, cid, headers, cookie)
        if ai_result and _is_content_related(title, ai_result):
            subtitle_text = ai_result
            subtitle_source = "AI语音识别字幕"

    has_subtitle = len(subtitle_text) > 50
    has_desc = len(desc) > 20
    is_long_video = len(subtitle_text) > 8000  # 长视频用更大截断

    return {
        "title": title,
        "subtitle": subtitle_text,
        "subtitle_source": subtitle_source,
        "desc": desc,
        "has_subtitle": has_subtitle,
        "has_desc": has_desc,
        "is_long_video": is_long_video,
    }


def _is_content_related(title, content):
    """
    校验字幕内容是否与视频标题相关。

    提取标题中的 2-gram 关键字，要求至少 2 个出现在字幕中。
    避免被「便当」这类单个常见词误匹配到不相关的内容。
    """
    if not content or len(content) < 100:
        return True  # 内容太少，无法判断，放行

    # 提取标题中的汉字序列
    title_chars = re.sub(r"[^\u4e00-\u9fff]", "", title)
    if len(title_chars) < 4:
        return True  # 标题太短，无法有效校验

    # 常见单字（出现在标题中但不具备区分度）
    common_chars = set("的一是不了人在有我他这那大小上个来去什么可就也对之后会")

    # 提取有区分度的 2-gram 关键字
    keywords = set()
    for i in range(len(title_chars) - 1):
        bg = title_chars[i : i + 2]
        if bg[0] not in common_chars and bg[1] not in common_chars:
            keywords.add(bg)

    # 如果所有 bigram 都含常见字，放宽条件
    if not keywords:
        for i in range(len(title_chars) - 1):
            keywords.add(title_chars[i : i + 2])

    if not keywords:
        return True

    # 在字幕前 3000 字中检查关键词出现次数
    sample = content[:3000]
    matches = sum(1 for kw in keywords if kw in sample)

    # 要求至少匹配 2 个关键词（防止单个常见词误匹配）
    return matches >= min(2, len(keywords))


def _fetch_subtitle_with_retry(bvid, cid, headers, title, max_retries=4):
    """
    获取字幕，带内容校验和重试。

    B 站 CDN 有时会返回其他视频的字幕缓存，
    通过内容-标题相关性校验来检测并重试。
    """
    for attempt in range(max_retries):
        result = _query_player_subtitle(bvid, cid, headers)
        if not result or len(result) < 50:
            return "", False  # 无字幕

        if _is_content_related(title, result):
            return result, True  # 内容通过校验

        # 内容未通过校验，可能是 CDN 缓存
        if attempt < max_retries - 1:
            time.sleep(0.5)  # 等待后重试

    # 所有重试均未通过校验
    return "", False


# =============================================================================
# DeepSeek API
# =============================================================================

def call_deepseek_api(api_key, model, messages, on_chunk=None):
    """
    调用 DeepSeek API（流式）

    参数:
        messages: 完整的消息列表
        on_chunk: 可选，每次收到内容片段时回调
    返回: 完整响应文本
    """
    headers = {
        "Authorization": f"Bearer {api_key}",
        "Content-Type": "application/json",
    }

    payload = {
        "model": model,
        "messages": messages,
        "stream": True,
        "temperature": 0.7,
        "max_tokens": 8192,
    }

    response = requests.post(
        "https://api.deepseek.com/v1/chat/completions",
        headers=headers,
        json=payload,
        stream=True,
        timeout=120,
    )

    if response.status_code == 401:
        raise Exception("API Key 认证失败，请检查 api.txt 中的 API Key 是否正确")
    if response.status_code == 402:
        raise Exception("API 余额不足，请充值")
    if response.status_code == 404:
        raise Exception("模型名称不存在，请在设置中检查模型名称是否正确")
    response.raise_for_status()

    full_content = ""
    for line in response.iter_lines():
        if not line:
            continue
        line = line.decode("utf-8").strip()
        if line.startswith("data: "):
            data_str = line[6:]
            if data_str == "[DONE]":
                break
            try:
                chunk = json.loads(data_str)
                choices = chunk.get("choices", [])
                if choices:
                    delta = choices[0].get("delta", {})
                    finish_reason = choices[0].get("finish_reason")
                    content = delta.get("content", "")
                    if finish_reason == "length":
                        msg = "\n\n[注意：总结被截断，内容可能不完整]"
                        full_content += msg
                        if on_chunk:
                            on_chunk(msg)
                    if content:
                        full_content += content
                        if on_chunk:
                            on_chunk(content)
            except json.JSONDecodeError:
                continue

    return full_content


# =============================================================================
# 主流程
# =============================================================================

def summarize(bvid, api_key, model, bili_cookie="", on_status=None, on_chunk=None):
    """
    完整总结流程：获取视频内容 -> 调用 DeepSeek API

    返回: (video_title, summary_text)
    """
    if on_status:
        on_status("正在获取视频信息...")

    content = get_bilibili_content(bvid, cookie=bili_cookie)
    title = content["title"]

    # 构建发送给 AI 的文本
    sources = []
    source_labels = []

    # 字幕优先（如有）
    if content["has_subtitle"]:
        max_len = 24000 if content.get("is_long_video") else 8000
        sources.append(f"视频字幕：\n{content['subtitle'][:max_len]}")
        label = content.get("subtitle_source") or "字幕"
        source_labels.append(label)
        if on_status:
            on_status(f"已获取{label}（约{len(content['subtitle'])}字），正在调用API总结...")
    elif content["has_desc"]:
        if on_status:
            on_status("该视频无可用字幕，将基于视频简介总结")

    # 简介附加（如有）
    if content["has_desc"]:
        sources.append(f"视频简介：\n{content['desc'][:2000]}")
        source_labels.append("简介")

    if not sources:
        if on_status:
            on_status("该视频无可用内容")
        raise Exception(
            "该视频没有可用的字幕和简介，无法生成总结。\n"
            "建议：在「设置」中配置 B 站 Cookie 以获取 AI 智能字幕。"
        )

    content_text = "\n\n".join(sources)
    source_desc = "+".join(source_labels)

    # 构建 prompt
    system_prompt = (
        "你是一个B站视频内容总结助手。请根据提供的视频内容，"
        "用中文输出一份**详细、完整**的视频总结。要求：\n"
        "1. 先一句话概括视频主题\n"
        "2. 然后分章节/分段详细总结核心内容（每个要点用一段话展开，"
        "包含具体细节、数据、案例）\n"
        "3. 最后给出整体总结\n"
        "注意：对于长视频，请输出足够详细的内容，不要过度精简。"
        "总字数应反映视频内容的丰富程度。"
    )

    if content["has_subtitle"]:
        pass  # 有字幕，不需要额外说明
    elif not content["has_subtitle"]:
        system_prompt += (
            "\n\n注意：本次总结仅基于视频简介，可能无法完整反映视频内容。"
            "请在总结开头说明这一点。"
        )

    user_prompt = f"请总结以下B站视频的核心内容：\n\n{content_text}"

    if on_status:
        on_status("正在生成总结...")

    summary = call_deepseek_api(
        api_key,
        model,
        [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_prompt},
        ],
        on_chunk=on_chunk,
    )

    return title, summary
