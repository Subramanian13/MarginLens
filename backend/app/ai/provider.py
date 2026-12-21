from dataclasses import dataclass, field
from typing import Any, Literal, Protocol

from openai import APIConnectionError, APIStatusError, AsyncOpenAI
from pydantic import BaseModel

from .schemas import GeneratedAnswer


@dataclass(frozen=True)
class FunctionCall:
    call_id: str
    name: str
    arguments: str


@dataclass(frozen=True)
class Usage:
    input_tokens: int = 0
    output_tokens: int = 0
    cached_input_tokens: int = 0
    reasoning_tokens: int = 0


@dataclass(frozen=True)
class Turn:
    status: Literal["completed", "refused", "incomplete", "failed"]
    text: str = ""
    calls: tuple[FunctionCall, ...] = ()
    items: tuple[dict[str, Any], ...] = ()
    usage: Usage | None = None
    model: str | None = None


class ProviderFailure(Exception):
    def __init__(self, reason: str, *, transient: bool = False) -> None:
        super().__init__(reason)
        self.reason = reason
        self.transient = transient


class Provider(Protocol):
    async def respond(
        self, *, model: str, instructions: str, items: list[dict], tools: list[dict], max_output_tokens: int,
    ) -> Turn: ...


@dataclass(frozen=True)
class OpenAIProvider:
    client: AsyncOpenAI = field(repr=False)

    @classmethod
    def create(cls, key: str, timeout: float) -> "OpenAIProvider":
        return cls(AsyncOpenAI(
            api_key=key, base_url="https://api.openai.com/v1", timeout=timeout, max_retries=0,
        ))

    async def close(self) -> None:
        await self.client.close()

    async def verify_model(self, model: str) -> str:
        try:
            return (await self.client.models.retrieve(model)).id
        except APIConnectionError:
            raise ProviderFailure("provider_connection_error") from None
        except APIStatusError as error:
            raise status_failure(error) from None

    async def respond(
        self, *, model: str, instructions: str, items: list[dict], tools: list[dict], max_output_tokens: int,
        schema: type[BaseModel] = GeneratedAnswer,
    ) -> Turn:
        try:
            response = await self.client.responses.create(
                model=model,
                instructions=instructions,
                input=items,
                tools=tools,
                parallel_tool_calls=bool(tools),
                store=False,
                include=["reasoning.encrypted_content"],
                reasoning={"effort": "low"},
                service_tier="default",
                max_output_tokens=max_output_tokens,
                text={"format": {
                    "type": "json_schema", "name": schema.__name__,
                    "strict": True, "schema": schema.model_json_schema(),
                }},
            )
        except APIConnectionError:
            raise ProviderFailure("provider_connection_error", transient=True) from None
        except APIStatusError as error:
            raise status_failure(error) from None

        usage = None
        if response.usage is not None:
            usage = Usage(
                input_tokens=response.usage.input_tokens, output_tokens=response.usage.output_tokens,
                cached_input_tokens=response.usage.input_tokens_details.cached_tokens,
                reasoning_tokens=response.usage.output_tokens_details.reasoning_tokens,
            )
        refusals = [
            part.refusal for item in response.output if item.type == "message"
            for part in item.content if part.type == "refusal"
        ]
        if refusals:
            return Turn("refused", text=" ".join(refusals), usage=usage, model=response.model)
        if response.status != "completed":
            status = "incomplete" if response.status == "incomplete" else "failed"
            return Turn(status, text=response.output_text, usage=usage, model=response.model)
        calls = tuple(
            FunctionCall(item.call_id, item.name, item.arguments)
            for item in response.output if item.type == "function_call"
        )
        if any(item.type not in {"function_call", "message", "reasoning"} for item in response.output):
            return Turn("failed", usage=usage, model=response.model)
        return Turn(
            "completed", text=response.output_text, calls=calls,
            items=tuple(item.model_dump(mode="json", exclude_none=True) for item in response.output) if calls else (),
            usage=usage, model=response.model,
        )


def status_failure(error: APIStatusError) -> ProviderFailure:
    status = error.status_code
    if status in (401, 403):
        return ProviderFailure("provider_access_denied")
    if status == 404:
        return ProviderFailure("model_unavailable")
    if status == 429:
        quota = error.code == "insufficient_quota"
        return ProviderFailure("provider_quota_exhausted" if quota else "provider_rate_limited", transient=not quota)
    if status >= 500:
        return ProviderFailure("provider_server_error", transient=True)
    return ProviderFailure("provider_request_rejected")
