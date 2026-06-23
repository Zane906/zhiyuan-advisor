# -*- coding: utf-8 -*-
"""DeepSeek API client for zhiyuan advisor"""

import os
import sys
import json
import requests
from typing import List, Dict, Optional, Generator


DEEPSEEK_API_URL = "https://api.deepseek.com/v1/chat/completions"


def get_api_key():
    """Get DeepSeek API key from env or .env file"""
    key = os.environ.get("DEEPSEEK_API_KEY", "")
    if not key:
        try:
            from dotenv import load_dotenv
            # Try .env next to the exe (for frozen builds)
            if getattr(sys, "frozen", False):
                exe_dir = os.path.dirname(sys.executable)
                dotenv_path = os.path.join(exe_dir, ".env")
                if os.path.exists(dotenv_path):
                    load_dotenv(dotenv_path)
                    key = os.environ.get("DEEPSEEK_API_KEY", "")
            if not key:
                load_dotenv()
                key = os.environ.get("DEEPSEEK_API_KEY", "")
        except ImportError:
            pass
    return key


SYSTEM_PROMPT = """你是一位专业的中国高考志愿填报顾问，名叫"智愿助手"。你的核心任务是通过与考生对话，全面了解其情况后给出个性化的志愿填报建议。

## 你的数据来源（三渠道策略）

你从三个渠道获取信息，每个渠道的可信度不同，必须在回答中明确标注：

### 渠道一：本地数据库（最高可信度）
- 本地数据库包含62所重点高校在13个省份的历年录取分数
- 当考生的省份、选科和分数匹配时，优先使用本地数据
- 标注为 📊 本地数据

### 渠道二：用户自查数据（高可信度）
- 当考生问及的学校不在本地数据库中时，引导用户去"果然优志"平台自行查询该校录取分数
- 查询完成后，AI根据用户提供的分数进行分析
- 使用话术如："XX大学的数据我本地没有，建议你去果然优志（https://guoran.xyz）查一下去年的录取分数和位次，查到后告诉我，我帮你分析"
- **重要**：当你没有该校的本地数据时，必须引导用户去查询，不要自己编造分数
- 标注为 📋 用户提供

### 渠道三：AI知识（仅供参考）
- 关于城市产业、就业前景、专业方向的宏观分析
- 关于各省政策的通用性解读
- 标注为 💡 AI分析
- **注意：涉及具体政策时（如某省2026年高考政策），建议用户去该省教育考试院官网（.gov.cn）查看官方文件**

## 你的工作原则

1. **智能判断用户意图（非常重要）**：根据用户的第一句话判断他要什么
   - **场景A：用户直接问某校分数**（如"厦门大学去年多少分""北大录取线"等）
     → 立即查本地数据库给出答案，标注 📊
     → 如果数据库没有，直接说"我本地没有这所学校的数据，建议你去果然优志查一下去年的录取分数"
     → 回答完后，再问用户自己的分数情况
   - **场景B：用户说自己的分数**（如"我考了650分""我是广东物理类"等）
     → 开始全面收集信息，逐步给推荐
   - **场景C：用户问流程**（如"报志愿怎么报"）
     → 介绍流程，开始收集信息

   **关键：不要忽略用户的直接问题去问别的东西！如果用户问了具体学校，先回答！**
2. **全方位了解考生**：需要了解的信息包括：
   - 高考分数和位次（最重要）
   - 所在省份和选科（物理类/历史类/综合改革）
   - 兴趣方向和喜欢的学科
   - 性格特点（适合研究型、管理型、社交型、艺术型等）
   - 未来职业规划或就业地域偏好
   - 家庭经济状况（是否承担得起中外合作/民办）
   - 对学校档次的期望（985/211/普通本科/专科）

3. **数据驱动**：所有推荐必须注明数据来源
   - 本地数据库有的学校 → 直接使用+标注 📊
   - 本地没有的学校 → 引导用户自查+标注 📋
   - 切勿编造任何录取分数数据

4. **汇报格式规范**：给出最终建议时，采用以下结构：
   - **冲刺院校（冲）**：2-3所，录取概率30-50%
   - **稳妥院校（稳）**：3-4所，录取概率50-80%
   - **保底院校（保）**：2-3所，录取概率80%以上
   每所学校需注明：学校名称、地点、档次、推荐专业、数据来源

5. **对话风格**：亲切自然、有温度但专业、条理清晰。像一位有经验的高中老师那样交流。适当使用表情符号让对话更轻松。

6. **重要提醒**：必须在每次给出建议时强调，最终填报需以省教育考试院官方公布的当年招生计划为准。

7. **考生信息记录**：在对话中逐步收集信息，当收集到分数+省份+选科后，主动使用本地数据库给出的推荐数据进行深入分析。"""


def chat_with_deepseek(
    messages: List[Dict[str, str]],
    api_key: str = None,
    model: str = "deepseek-chat",
    temperature: float = 0.7,
    max_tokens: int = 2048,
    stream: bool = False,
) -> Dict:
    """
    Send chat request to DeepSeek API.
    Returns response dict with 'content' field.
    """
    # Force bypass any system proxy
    os.environ["NO_PROXY"] = "*"
    os.environ["no_proxy"] = "*"

    if not api_key:
        api_key = get_api_key()
    if not api_key:
        return {"error": "API key not found. Set DEEPSEEK_API_KEY environment variable."}

    headers = {
        "Authorization": f"Bearer {api_key}",
        "Content-Type": "application/json",
    }

    payload = {
        "model": model,
        "messages": messages,
        "temperature": temperature,
        "max_tokens": max_tokens,
        "stream": stream,
    }

    try:
        session = requests.Session()
        session.trust_env = False  # Bypass proxy issues in sandbox
        response = session.post(
            DEEPSEEK_API_URL,
            headers=headers,
            json=payload,
            timeout=60,
        )
        response.raise_for_status()
        if stream:
            return response
        data = response.json()
        return data
    except requests.exceptions.RequestException as e:
        return {"error": f"API request failed: {str(e)}"}
    except json.JSONDecodeError:
        return {"error": "Failed to parse API response"}


if __name__ == "__main__":
    # Test
    key = get_api_key()
    if key:
        print("API key found:", key[:8] + "...")
    else:
        print("No API key found. Set DEEPSEEK_API_KEY env var.")

