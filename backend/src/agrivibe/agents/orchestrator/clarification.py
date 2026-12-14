
import logging
from typing import Literal

from langchain.agents.middleware import AgentMiddleware, hook_config
from langchain_core.messages import AIMessage, HumanMessage
from pydantic import BaseModel, Field

from agrivibe.agents.orchestrator.memory import (
    QUESTION_REQUIREMENTS,
    AgriVibeState,
)
from agrivibe.core.guardrails import redact_pii

logger = logging.getLogger(__name__)


class QuestionDetails(BaseModel):
    """Information explicitly provided by the farmer."""

    question_type: Literal["knowledge", "field_state", "decision"]

    field_id: str | None = Field(
        default=None,
        description="The field name or ID provided by the farmer.",
    )

    problem: str | None = Field(
        default=None,
        description="The actual crop problem or reason for the decision.",
    )


CLASSIFICATION_PROMPT = """
Classify the farmer's request and extract the information provided.

Question types:
- knowledge: general agricultural facts, instructions, rates or schedules.
- field_state: questions about the condition of a particular field.
- decision: whether the farmer should perform an agricultural action.

Rules:
- Extract only information provided by the farmer.
- Do not invent a field or problem.
- Spraying is an action, not a crop problem.
- Leaf blast, yellowing leaves and pest damage are examples of problems.
- A stated fertiliser application purpose or crop nutrition need
  can be a problem.
- General knowledge questions do not require a field or problem.
- When answering a clarification question, interpret the reply
  together with the original request and known details.
- Return extracted information only. Do not answer the farmer.
"""


class ClarificationMiddleware(AgentMiddleware):
    """Checks required information before specialist execution."""

    state_schema = AgriVibeState

    def __init__(self, model, classifier=None):
        super().__init__()
        self.classifier = (
            classifier
            if classifier is not None
            else model.with_structured_output(QuestionDetails)
        )

    @hook_config(can_jump_to=["end"])
    async def abefore_agent(self, state, runtime):
        human_messages = [
            message
            for message in state["messages"]
            if isinstance(message, HumanMessage)
        ]

        if not human_messages:
            return None

        latest_message = human_messages[-1].text
        pending = state.get("clarification")

        original_question = (
            pending["original_question"]
            if pending
            else latest_message
        )

        # Read previously saved field information.
        saved_field = None

        if runtime.store is not None:
            saved = runtime.store.get(
                ("farmers", runtime.context.user_id),
                "farm",
            )

            if saved is not None:
                saved_field = saved.value.get("field_id")

        # Extract information without calling specialist tools.
        try:
            details = await self.classifier.ainvoke([
                {
                    "role": "system",
                    "content": CLASSIFICATION_PROMPT,
                },
                {
                    "role": "user",
                    "content": (
                        f"Original request: {original_question}\n"
                        f"Known clarification details: {pending}\n"
                        f"Latest farmer message: {latest_message}"
                    ),
                },
            ])

        except Exception as error:  # noqa: BLE001
            logger.warning(
                "Question classification failed: %s",
                redact_pii(str(error)),
            )

            return {
                "status": "answered",
                "clarification": pending,
                "messages": [
                    AIMessage(
                        content=(
                            "I couldn't process your request right now. "
                            "Please try again shortly."
                        )
                    )
                ],
                "jump_to": "end",
            }

        question_type = (
            "decision" if pending else details.question_type
        )

        # Knowledge and field-state questions retain baseline behaviour.
        if question_type != "decision":
            return {
                "status": "answered",
                "clarification": None,
            }

        field_id = (
            details.field_id
            or (pending.get("field_id") if pending else None)
            or saved_field
        )

        problem = (
            details.problem
            or (pending.get("problem") if pending else None)
        )

        questions_asked = (
            pending["questions_asked"] if pending else 0
        )

        known_details = {
            "field_id": field_id,
            "problem": problem,
        }

        missing = [
            name
            for name in QUESTION_REQUIREMENTS["decision"]
            if not known_details.get(name)
        ]

        # All required information is available.
        if not missing:
            return {
                "status": "answered",
                "clarification": None,
            }

        # Never ask more than two consecutive questions.
        if questions_asked >= 2:
            return {
                "status": "answered",
                "clarification": None,
                "messages": [
                    AIMessage(
                        content=(
                            "I don't have enough information to make "
                            "a safe recommendation for your field."
                        )
                    )
                ],
                "jump_to": "end",
            }

        awaiting = missing[0]

        question = (
            "Which field is this about?"
            if awaiting == "field_id"
            else "What problem are you experiencing?"
        )

        return {
            "status": "needs_clarification",
            "clarification": {
                "original_question": original_question,
                "field_id": field_id,
                "problem": problem,
                "questions_asked": questions_asked + 1,
                "awaiting": awaiting,
            },
            "messages": [AIMessage(content=question)],
            "jump_to": "end",
        }
