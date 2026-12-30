from fastapi import APIRouter, Depends
from fastapi.responses import JSONResponse, StreamingResponse
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.response import fail_internal
from app.features.ai import service
from app.features.ai.schemas import chatRequest, chatResponse

router = APIRouter(tags=["AI"])


# 流式接口返回纯文本；非流式错误统一走项目约定的错误信封。
@router.post("/ai/chat")
async def query_chat(request: chatRequest, db: Session = Depends(get_db)):
    try:
        if request.stream:
            return StreamingResponse(
                service.ask_stream(db, request.question),
                media_type="text/plain; charset=utf-8",
            )
        return chatResponse(answer=await service.ask(db, request.question))
    except Exception as e:
        return JSONResponse(
            status_code=500,
            content={"status": "error", "message": fail_internal(e, "AI 对话")["message"], "data": None},
        )
