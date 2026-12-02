"""Build the ASGI application: the agent card plus the JSON-RPC route."""

from a2a.server.agent_execution import AgentExecutor
from a2a.server.request_handlers import DefaultRequestHandler
from a2a.server.routes import create_agent_card_routes, create_jsonrpc_routes
from a2a.server.tasks import InMemoryTaskStore
from a2a.types import AgentCard
from starlette.applications import Starlette

from a2a_reviewer.card import build_agent_card
from a2a_reviewer.executor import ReviewExecutor


def build_app(
    *, agent_card: AgentCard | None = None, executor: AgentExecutor | None = None
) -> Starlette:
    """Build the app; the arguments exist so tests can inject a card or executor."""
    card = agent_card or build_agent_card()
    handler = DefaultRequestHandler(
        agent_executor=executor or ReviewExecutor(),
        task_store=InMemoryTaskStore(),
        agent_card=card,
    )
    routes = [
        *create_agent_card_routes(card),
        *create_jsonrpc_routes(handler, rpc_url="/"),
    ]
    return Starlette(routes=routes)
