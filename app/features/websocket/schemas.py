from typing import Any
from pydantic import BaseModel, Field

class WebSocketMessage(BaseModel):
    event: str = Field(..., description="消息事件类型")
    data: dict[str, Any] = Field(
        default_factory=dict,
        description="消息数据"
    )
    request_id: str | None = None


class WebSocketResponse(BaseModel):
    event: str
    data: dict[str, Any] = Field(default_factory=dict)
    request_id: str | None = None

# 前端发送的消息：
# {
#     "event": "message",
#     "data": {
#         "content": "你好，服务器"
#     },
#     "request_id": "123"
# }

# 后端返回的消息：
# {
#     "event": "message",
#     "data": {
#         "content": "服务器收到消息"
#     },
#     "request_id": "123"
# }
