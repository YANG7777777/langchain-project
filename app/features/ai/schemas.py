from pydantic import BaseModel, Field


class chatResponse(BaseModel):
    answer: str = Field(..., description="回答内容")


class chatRequest(BaseModel):
    question: str = Field(..., min_length=1, max_length=4000, description="用户问题")
    stream: bool = Field(False, description="是否流式返回")
