from __future__ import annotations

from typing import Annotated

from fastapi import Depends, Request

from app.llm.client import LLMClient


def get_llm(request: Request) -> LLMClient:
    llm: LLMClient = request.app.state.llm
    return llm


Llm = Annotated[LLMClient, Depends(get_llm)]
