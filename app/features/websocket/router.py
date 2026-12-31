from typing import Optional

from fastapi import APIRouter, Query, WebSocket, WebSocketDisconnect, status

from app.core.auth import parse_token_user
from app.features.websocket.manager import manager
from app.features.websocket.service import websocket_service

router = APIRouter()


@router.websocket("/ws")
async def websocket_endpoint(
    websocket: WebSocket,
    token: Optional[str] = Query(default=None, description="JWT 访问令牌"),
):
    # 浏览器 WebSocket 无法设置 Authorization 头，因此优先支持查询参数；
    # 非浏览器客户端仍然可以通过 Authorization: Bearer <token> 连接。
    authorization = websocket.headers.get("authorization", "")
    if not token and authorization.lower().startswith("bearer "):
        token = authorization[7:].strip()

    user = parse_token_user(token)
    if user is None:
        await websocket.close(
            code=status.WS_1008_POLICY_VIOLATION,
            reason="未登录或登录已过期",
        )
        return

    # user_id 必须来自已验签的 JWT，不能信任客户端传入的路径或消息内容。
    user_id = user["user_id"]

    # 建立连接
    await manager.connect(user_id, websocket)

    try:
        while True:
            # 接收前端消息
            raw_message = await websocket.receive_text()

            # 交给service处理
            response = await websocket_service.handle_message(
                user_id,
                raw_message,
            )

            # 返回处理结果
            await websocket.send_json(response)

    except WebSocketDisconnect:
        # 客户端断开，清理连接
        manager.disconnect(user_id, websocket)

    except Exception:
        manager.disconnect(user_id, websocket)
        raise
