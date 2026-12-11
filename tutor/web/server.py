"""Local HTTP server and token endpoint for the Spanish Voice Tutor web client."""

from __future__ import annotations

import logging
import os
import sys
import uuid
from pathlib import Path
from aiohttp import web

# Ensure tutor package is on sys.path
_TUTOR_ROOT = Path(__file__).resolve().parent.parent
if str(_TUTOR_ROOT) not in sys.path:
    sys.path.insert(0, str(_TUTOR_ROOT))

from config import config
from livekit import api

logger = logging.getLogger("spanish-tutor.web")
logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(name)s: %(message)s")


async def handle_token(request: web.Request) -> web.Response:
    """Generate and return a LiveKit access token for the browser client."""
    if not config.livekit.api_key or not config.livekit.api_secret or not config.livekit.url:
        logger.error("LiveKit credentials not configured in environment")
        return web.json_response(
            {"error": "LiveKit credentials not configured on server"},
            status=500,
        )

    # Optional query parameters
    room_name = request.query.get("room", "spanish-tutor-session")
    participant_name = request.query.get("name", "Learner")
    identity = f"learner_{uuid.uuid4().hex[:8]}"

    try:
        token = (
            api.AccessToken(config.livekit.api_key, config.livekit.api_secret)
            .with_identity(identity)
            .with_name(participant_name)
            .with_grants(
                api.VideoGrants(
                    room_join=True,
                    room=room_name,
                    can_publish=True,
                    can_subscribe=True,
                    can_publish_data=True,
                )
            )
            # The worker is registered with agent_name="spanish-tutor" (explicit dispatch),
            # so LiveKit only sends it to rooms whose token asks for it.
            .with_room_config(
                api.RoomConfiguration(
                    agents=[api.RoomAgentDispatch(agent_name="spanish-tutor")]
                )
            )
            .to_jwt()
        )

        logger.info("Minted token for participant %s in room %s", identity, room_name)
        return web.json_response(
            {
                "token": token,
                "url": config.livekit.url,
                "room": room_name,
                "identity": identity,
            }
        )
    except Exception as e:
        logger.exception("Failed to generate token")
        return web.json_response({"error": str(e)}, status=500)


async def handle_index(request: web.Request) -> web.FileResponse:
    """Serve the single-page web app."""
    index_path = Path(__file__).parent / "index.html"
    return web.FileResponse(index_path)


async def handle_image(request: web.Request) -> web.FileResponse:
    """Serve the illustration shown on the left of the page (kept in tutor/)."""
    return web.FileResponse(_TUTOR_ROOT / "spanish_tutor.png")


def create_app() -> web.Application:
    """Create and configure the aiohttp web application."""
    app = web.Application()
    app.router.add_get("/", handle_index)
    app.router.add_get("/index.html", handle_index)
    app.router.add_get("/spanish_tutor.png", handle_image)
    app.router.add_get("/api/token", handle_token)
    return app


def run_server(port: int | None = None) -> None:
    """Run the web server."""
    port = port or config.web_port
    app = create_app()
    logger.info("Starting web client and token server on http://localhost:%d", port)
    web.run_app(app, host="0.0.0.0", port=port)


if __name__ == "__main__":
    run_server()
