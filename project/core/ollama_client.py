# -*- coding: utf-8 -*-
"""Ollama 本地 API 客户端：对话、JSON 生成、连线检测与容错解析。"""
import json
import re
from typing import Any, Dict, List, Optional

import requests

from config.settings import OLLAMA_BASE_URL, OLLAMA_MODEL, OLLAMA_TIMEOUT


class OllamaClient:
    """封装 Ollama HTTP API，支援 chat 与严格 JSON 输出。"""

    def __init__(
        self,
        base_url: Optional[str] = None,
        model: Optional[str] = None,
        timeout: Optional[int] = None,
    ):
        self.base_url = (base_url or OLLAMA_BASE_URL).rstrip("/")
        self.model = model or OLLAMA_MODEL
        self.timeout = timeout if timeout is not None else OLLAMA_TIMEOUT

    def strip_think_tags(self, text: str) -> str:
        """剔除模型输出中的思考标签区块（含用户指定的 redacted_thinking 与常见 think）。"""
        if not text:
            return text
        patterns = [
            r"<think>.*?</think>",
            r"\u003cthink\u003e.*?\u003c/think\u003e",
        ]
        out = text
        for pat in patterns:
            out = re.sub(pat, "", out, flags=re.DOTALL | re.IGNORECASE)
        return out.strip()

    def extract_json(self, text: str) -> Optional[Any]:
        """从文本中提取 JSON 对象或数组，容错解析。"""
        if not text:
            return None
        cleaned = self.strip_think_tags(text)
        # 直接解析
        try:
            return json.loads(cleaned)
        except json.JSONDecodeError:
            pass
        # 提取第一个 { ... } 或 [ ... ]
        for opener, closer in (("{", "}"), ("[", "]")):
            start = cleaned.find(opener)
            if start == -1:
                continue
            depth = 0
            for i in range(start, len(cleaned)):
                if cleaned[i] == opener:
                    depth += 1
                elif cleaned[i] == closer:
                    depth -= 1
                    if depth == 0:
                        chunk = cleaned[start : i + 1]
                        try:
                            return json.loads(chunk)
                        except json.JSONDecodeError:
                            break
        return None

    def check_connection(self) -> bool:
        """检测 Ollama 服务是否可达。"""
        try:
            r = requests.get(f"{self.base_url}/api/tags", timeout=min(5, self.timeout))
            return r.status_code == 200
        except requests.RequestException:
            return False

    def list_models(self) -> List[str]:
        """获取本地已下载的模型列表。"""
        try:
            r = requests.get(f"{self.base_url}/api/tags", timeout=min(5, self.timeout))
            if r.status_code == 200:
                data = r.json()
                models = data.get("models", [])
                return [m.get("name", "") for m in models if m.get("name")]
            return []
        except requests.RequestException:
            return []

    def chat(
        self,
        user_prompt: str,
        system_prompt: Optional[str] = None,
        model: Optional[str] = None,
        stream: bool = False,
    ) -> str:
        """调用 /api/chat，返回助手完整文本。"""
        mdl = model or self.model
        messages: List[Dict[str, str]] = []
        if system_prompt:
            messages.append({"role": "system", "content": system_prompt})
        messages.append({"role": "user", "content": user_prompt})

        payload = {"model": mdl, "messages": messages, "stream": stream}
        url = f"{self.base_url}/api/chat"
        resp = requests.post(url, json=payload, timeout=self.timeout)
        resp.raise_for_status()
        data = resp.json()
        msg = data.get("message") or {}
        return (msg.get("content") or "").strip()

    def generate_json(
        self,
        user_prompt: str,
        system_prompt: Optional[str] = None,
        model: Optional[str] = None,
    ) -> Optional[Any]:
        """要求模型输出 JSON，解析并返回 Python 对象；失败返回 None。"""
        sys_p = system_prompt or ""
        sys_p += "\n你必须只输出合法 JSON，不要 Markdown 代码块，不要额外说明文字。"
        try:
            raw = self.chat(user_prompt, system_prompt=sys_p, model=model)
            print(raw)
        except requests.RequestException:
            return None
        return self.extract_json(raw)
