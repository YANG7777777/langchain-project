"""conversations 表的数据访问。不提交事务。"""

from sqlalchemy.orm import Session

from app.features.ai.models import Conversation


def add(db: Session, *, question: str, answer: str) -> Conversation:
    conversation = Conversation(question=question, answer=answer)
    db.add(conversation)
    return conversation
