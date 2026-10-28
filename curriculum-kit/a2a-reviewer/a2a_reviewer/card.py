"""The agent card the reviewer publishes.

The card is the discovery contract: `dojo enroll` reads it from
`/.well-known/agent-card.json` and checks that the `review` skill exists before it
sends a `review.v1` request.
"""

from a2a.types import (
    AgentCapabilities,
    AgentCard,
    AgentInterface,
    AgentSkill,
)

CARD_URL = "http://127.0.0.1:8765/"
SKILL_ID = "review"
VERSION = "0.1.0"
_JSON = "application/json"


def build_agent_card() -> AgentCard:
    """Build the public card: one JSON-RPC 1.0 interface and one skill."""
    return AgentCard(
        name="dojo reference reviewer",
        description=(
            "A deterministic A2A reviewer for dojo curricula. It reads a review.v1 "
            "request and returns an advisory ReviewResult; it runs no model."
        ),
        version=VERSION,
        supported_interfaces=[
            AgentInterface(
                protocol_binding="JSONRPC",
                protocol_version="1.0",
                url=CARD_URL,
            )
        ],
        default_input_modes=[_JSON],
        default_output_modes=[_JSON],
        capabilities=AgentCapabilities(streaming=False),
        skills=[
            AgentSkill(
                id=SKILL_ID,
                name="Review a submission",
                description=(
                    "Review a graded submission from its statement, files, evidence and "
                    "grade. Returns ReviewResult JSON: summary, strengths, improvements, "
                    "next_steps and quality."
                ),
                tags=["review"],
                input_modes=[_JSON],
                output_modes=[_JSON],
            )
        ],
    )
