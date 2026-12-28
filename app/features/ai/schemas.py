from pydantic import BaseModel, Field


class DeepSeekResponse(BaseModel):
    answer: str = Field(..., description="回答内容")


class DeepSeekRequest(BaseModel):
    question: str = Field(..., min_length=1, description="用户问题")
    stream: bool = Field(False, description="是否流式返回")
