from enum import Enum

class WebSocketEvent(str, Enum):
    # 连接心跳
    PING = "ping"
    PONG = "pong"

    # 通用消息
    MESSAGE = "message"

    # 通知
    NOTIFICATION = "notification"

    # 错误
    ERROR = "error"
