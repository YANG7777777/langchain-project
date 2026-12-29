from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import StreamingResponse
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.features.ai import service
from app.features.ai.schemas import chatRequest, chatResponse

router = APIRouter(tags=["AI"])


# 该接口不使用 {status, message, data} 信封，出错返回 HTTP 500，所以不走 handle_errors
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
        raise HTTPException(status_code=500, detail=str(e))
