from fastapi import Request

from .eval_schemas import EvaluationProfile, EvaluationToken


async def issue_token(body: EvaluationProfile, request: Request) -> EvaluationToken:
    return await request.app.state.evaluation.create(body)
