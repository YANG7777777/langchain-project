from pydantic import ValidationError

from app.features.websocket.events import WebSocketEvent
from app.features.websocket.manager import manager
from app.features.websocket.schemas import (WebSocketMessage, WebSocketResponse)


class WebSocketService:

    async def handle_message(self, user_id: int, raw_message: str):
        # 处理客户端消息

        try:
            message = WebSocketMessage.model_validate_json(raw_message)
        except ValidationError:
            return WebSocketResponse(
                event=WebSocketEvent.ERROR.value,
                data={"message": "消息格式错误"}
            ).model_dump(exclude_none=True)

        # 心跳
        if message.event == WebSocketEvent.PING.value:
            response = WebSocketResponse(
                event=WebSocketEvent.PONG.value,
                data={"message": "连接正常·"},
                request_id=message.request_id
            )

        elif message.event == WebSocketEvent.MESSAGE.value:
            content = message.data.get("content", "")

            response = WebSocketResponse(
                event=WebSocketEvent.MESSAGE.value,
                data={
                    "connect": f"服务器收到：{content}"
                },
                request_id=message.request_id,
            )

        else:
            response =  WebSocketResponse(
                event=WebSocketEvent.ERROR.value,
                data={"message": "暂不支持该事件"},
                request_id=message.request_id,
            )

        return response.model_dump(exclude_none=True)


    async def send_notification(self, user_id: int, content: str):
        """向指定用户发送通知"""

        await manager.send_to_user(
            user_id,
            WebSocketResponse(
                event=WebSocketEvent.NOTIFICATION.value,
                data={"content": content},
            ).model_dump(exclude_none=True),
        )


# 创建业务处理实例
websocket_service = WebSocketService()
