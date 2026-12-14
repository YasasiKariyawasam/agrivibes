from uuid import uuid4

from langchain_core.callbacks import BaseCallbackHandler
from langchain_core.messages import AIMessage, BaseMessage

from agrivibe.agents.orchestrator.memory import FarmerContext
from agrivibe.core.guardrails import (
    REFUSAL,
    check_input_injection,
    redact_pii,
    start_recording,
)
from agrivibe.core.tracing import Observability, run_config
from agrivibe.models.chat import ChatResponse
from agrivibe.service.answering import current_turn


def tools_called(messages: list[BaseMessage]) -> list[str]:
    """Lists the tools the orchestrator called, in order.

    Args:
        messages: The orchestrator's messages for one turn.

    Returns:
        The tool names. A specialist's own tool calls are not here: they stay inside
        the specialist's run.
    """
    return [call["name"] for message in messages if isinstance(message, AIMessage) for call in message.tool_calls]


class ChatService:
    """Runs the farmer's messages through the orchestrator."""

    def __init__(
        self,
        orchestrator,
        tracer: BaseCallbackHandler | None = None,
        observability: Observability | None = None,
        tags: list[str] | None = None,
        guardrails: bool = True,
    ):
        """Initializes the service.

        Args:
            orchestrator: The agent built by `build_orchestrator`.
            tracer: A callback handler to trace with, or None. Tests pass a recording one.
            observability: Langfuse, one trace per turn with a known id (Lesson 3). Takes precedence over `tracer`.
            tags: Tags for every trace, for example ["guardrails:on"].
        """
        self.orchestrator = orchestrator
        self.tracer = tracer
        self.observability = observability
        self.tags = tags or []
        self.guardrails = guardrails
    async def chat(self, message: str, user_id: str, thread_id: str | None = None) -> ChatResponse:
        """Sends one message to the orchestrator and returns its reply.

        Args:
            message: What the farmer wrote.
            user_id: Who wrote it. Keys the farmer's long-term memory.
            thread_id: The conversation to continue. A new one is started when empty.

        Returns:
            The reply, the tools the orchestrator called for it, and the saved requirements
            and findings.
        
        """
        # Redact personal information before tracing and agent execution.
        safe_message = redact_pii(message)
        thread_id = thread_id or str(uuid4())
        trace_id, tracer = None, self.tracer
        if self.observability is not None:
            trace_id, tracer = self.observability.new_trace()
        events = start_recording()  # guardrails and tool errors append here during the run
        if self.guardrails and check_input_injection(safe_message):

            if self.observability is not None and trace_id is not None:
              self.observability.record_events(trace_id, events)

            return ChatResponse(
                message=safe_message,
                user_id=user_id,
                thread_id=thread_id,
                answer=REFUSAL,
                tools_called=[],
                requirements=None,
                findings={},
                trace_id=trace_id,
                guardrails=sorted({name for name, _ in events}),
    )
        result = await self.orchestrator.ainvoke(
          {"messages": [{"role": "user", "content": safe_message}], "findings": {},"status": "answered",},
          run_config("chat", thread_id, tracer, user_id, self.tags),
          context=FarmerContext(user_id=user_id),
        )
        # Process the result from the orchestrator.
        if self.observability is not None and trace_id is not None:
            self.observability.record_events(trace_id, events)

             # Redact personal information from the final response.
        safe_answer = redact_pii(result["messages"][-1].text)
        safe_findings = redact_pii(result.get("findings") or {})
        safe_requirements = redact_pii(result.get("requirements"))

        return ChatResponse(
            message=safe_message,
            user_id=user_id,
            thread_id=thread_id,
            answer=safe_answer,
            status=result.get("status", "answered"),
            tools_called=tools_called(current_turn(result["messages"])),
            requirements=safe_requirements,
            findings=safe_findings,
            trace_id=trace_id,
            guardrails=sorted({name for name, _ in events}),
           
        )
