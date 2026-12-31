# - 用户建立连接。
# - 用户断开连接。
# - 向指定用户发送消息。
# - 向所有在线用户广播消息。

from collections import defaultdict
from fastapi import WebSocket


class ConnectionManager:
    # 一个用户可以有多个连接，例如多个浏览器标签页
    def __init__(self) -> None:
        self.active_connections: dict[int, set[WebSocket]] = defaultdict(set)

    async def connect(self, user_id: int, websocket: WebSocket):
        """建立 WebSocket 连接"""
        await websocket.accept()
        self.active_connections[user_id].add(websocket)

    def disconnect(self, user_id: int, websocket: WebSocket):
        """ 断开 WebSocket 连接"""
        connections = self.active_connections.get(user_id)

        if connections:
            # 移除当前连接
            connections.discard(websocket)

            # 如果用户没有其他连接，删除用户记录
            if not connections:
                self.active_connections.pop(user_id, None)

    async def send_to_user(self, user_id: int, message: dict):
        # 向指定的用户发送消息
        connections = self.active_connections.get(user_id, set())

        for connection in list(connections):
            try:
                await connection.send_json(message)
            except Exception:
                self.disconnect(user_id, connection)

    async def broadcast(self, message: dict):
        # 向所有用户广播消息
        for user_id, connections in list(self.active_connections.items()):
            for connection in list(connections):
                try:
                    await connection.send_json(message)
                except Exception:
                    self.disconnect(user_id, connection)

    def get_online_users(self) -> list[int]:
        # 获取在线用户ID
        return list(self.active_connections.keys())


# 创建全局连接管理器
manager = ConnectionManager()
