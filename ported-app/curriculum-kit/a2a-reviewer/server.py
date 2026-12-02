"""Run the reference reviewer.

    uv run python server.py

It serves the agent card and the A2A JSON-RPC endpoint on 127.0.0.1:8765. The
engine discovers the card at `/.well-known/agent-card.json`; nothing is spawned by
dojo, so keep this process running for enrollment and review.
"""

import uvicorn

from a2a_reviewer.app import build_app
from a2a_reviewer.card import CARD_URL

HOST = "127.0.0.1"
PORT = 8765


def main() -> None:
    """Serve the app with uvicorn until interrupted."""
    print(f"dojo reference reviewer listening on {CARD_URL}")
    uvicorn.run(build_app(), host=HOST, port=PORT)


if __name__ == "__main__":
    main()
