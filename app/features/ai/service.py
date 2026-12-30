"""AI 对话业务逻辑：调用大模型并保存问答记录。"""

import logging
from typing import AsyncIterator, Optional

from sqlalchemy.orm import Session

from app.features.ai import repository as repo
from app.features.ai.client import DeepSeekClient

_client: Optional[DeepSeekClient] = None
logger = logging.getLogger("app.ai")


def _get_client() -> DeepSeekClient:
    """延迟初始化：未配置 AI 密钥时不能影响 HR 主服务启动。"""
    global _client
    if _client is None:
        _client = DeepSeekClient()
    return _client


async def ask(db: Session, question: str) -> str:
    answer = await _get_client().query(question)
    conversation = repo.add(db, question=question, answer=answer)
    db.commit()
    db.refresh(conversation)
    return answer


async def ask_stream(db: Session, question: str) -> AsyncIterator[str]:
    """逐段产出回答，全部产出后再落库。

    此时响应头已经发出，出错只能把错误信息写进流里。
    """
    full_answer = []
    try:
        async for chunk in _get_client().query_astream(question):
            full_answer.append(chunk)
            yield chunk
        repo.add(db, question=question, answer="".join(full_answer))
        db.commit()
    except Exception as exc:
        logger.exception("AI 流式对话失败: %s", exc)
        yield "\n[错误] AI 服务暂时不可用，请稍后重试"
