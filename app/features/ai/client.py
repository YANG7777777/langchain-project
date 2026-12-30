"""大模型调用封装（LangChain + OpenAI 兼容接口）。"""

import logging
from typing import AsyncIterator

from langchain_core.prompts import ChatPromptTemplate
from langchain_openai import ChatOpenAI

from app.core.config import LLM_BASE_URL, LLM_MODEL_NAME, OPENAI_API_KEY

logger = logging.getLogger("app.ai")

SYSTEM_PROMPT = (
    "你是人事考勤系统的 AI 助手，帮助用户理解请假、加班、打卡、"
    "部门组织、账号与员工信息等功能。"
    "回答简洁、准确，使用中文；不确定时请如实说明，不要编造系统不存在的功能。"
)


class DeepSeekClient:
    def __init__(self):
        if not OPENAI_API_KEY:
            raise ValueError("未找到 OPENAI_API_KEY，请检查 .env 文件")
        try:
            self.model = ChatOpenAI(
                model=LLM_MODEL_NAME,
                api_key=OPENAI_API_KEY,
                base_url=LLM_BASE_URL,
                timeout=30,
                max_retries=1,
            )
            self.prompt = ChatPromptTemplate.from_messages(
                [("system", SYSTEM_PROMPT), ("user", "{input}")]
            )
        except Exception as e:
            logger.exception("模型初始化失败: %s", e)
            raise

    async def query(self, question: str) -> str:
        try:
            formatted_prompt = self.prompt.invoke({"input": question})
            model_response = await self.model.ainvoke(formatted_prompt)
            return str(model_response.content)
        except Exception as e:
            logger.exception("AI 调用失败: %s", e)
            raise

    async def query_astream(self, question: str) -> AsyncIterator[str]:
        try:
            formatted_prompt = self.prompt.invoke({"input": question})
            async for chunk in self.model.astream(formatted_prompt):
                content = chunk.content
                if content:
                    yield content
        except Exception as e:
            logger.exception("AI 流式调用失败: %s", e)
            raise
