"""AI 对话业务逻辑：调用大模型并保存问答记录。"""

from typing import AsyncIterator

from sqlalchemy.orm import Session

from app.features.ai import repository as repo
from app.features.ai.client import DeepSeekClient

client = DeepSeekClient()


async def ask(db: Session, question: str) -> str:
    answer = await client.query(question)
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
        async for chunk in client.query_astream(question):
            full_answer.append(chunk)
            yield chunk
        repo.add(db, question=question, answer="".join(full_answer))
        db.commit()
    except Exception as e:
        yield f"\n[Error: {str(e)}]"
