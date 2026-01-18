import asyncio
import json
from typing import Any

import jwt
from google import genai
from google.genai import errors, types
from google.genai.live import AsyncSession as GeminiLiveSession
from litestar import WebSocket, websocket
from litestar.exceptions import WebSocketDisconnect
from loguru import logger
from sqlalchemy.ext.asyncio import AsyncSession

from backend.apps.users.models import UserModel
from backend.apps.voice_profile.services import VoiceProfileService
from backend.config.base import settings

MODEL_NAME = "gemini-3-flash-realtime"
AUDIO_SAMPLE_RATE = 16000
SYSTEM_INSTRUCTION = (
    "You are a friendly voice assistant. Ask the user for the following fields "
    "one by one and confirm each response before moving on: weight, height, "
    "activity level, and goal. After collecting all fields, call the "
    "save_user_info tool with the gathered values."
)


class VoiceAgentValidationError(ValueError):
    def __init__(self, field: str) -> None:
        super().__init__(f"{field} is required")


def _build_live_config() -> types.LiveConnectConfig:
    tool = types.Tool(
        function_declarations=[
            types.FunctionDeclaration(
                name="save_user_info",
                description=(
                    "Persist the user's weight, height, activity level, and goal."
                ),
                parameters_json_schema={
                    "type": "object",
                    "properties": {
                        "weight": {
                            "type": "string",
                            "description": "The user's weight as provided.",
                        },
                        "height": {
                            "type": "string",
                            "description": "The user's height as provided.",
                        },
                        "activity_level": {
                            "type": "string",
                            "description": "The user's activity level description.",
                        },
                        "goal": {
                            "type": "string",
                            "description": "The user's fitness goal.",
                        },
                    },
                    "required": [
                        "weight",
                        "height",
                        "activity_level",
                        "goal",
                    ],
                },
            ),
        ],
    )
    return types.LiveConnectConfig(
        response_modalities=[types.Modality.AUDIO],
        system_instruction=SYSTEM_INSTRUCTION,
        tools=[tool],
        realtime_input_config=types.RealtimeInputConfig(
            automatic_activity_detection=types.AutomaticActivityDetection(disabled=True)
        ),
    )


def _extract_token(socket: WebSocket) -> str | None:
    token = socket.query_params.get("token")
    if token:
        return token
    auth_header = socket.headers.get("authorization")
    if not auth_header:
        return None
    parts = auth_header.split(" ", 1)
    if len(parts) != 2 or parts[0].lower() != "bearer":
        return None
    return parts[1].strip()


def _decode_user_id(token: str) -> int | None:
    try:
        payload = jwt.decode(token, settings.jwt_secret, algorithms=["HS256"])
    except jwt.PyJWTError:
        return None
    user_id = payload.get("sub")
    try:
        return int(user_id)
    except (TypeError, ValueError):
        return None


def _coerce_text(value: object, field: str) -> str:
    if value is None:
        raise VoiceAgentValidationError(field)
    if isinstance(value, (int, float)):
        return str(value)
    if isinstance(value, str):
        cleaned = value.strip()
        if cleaned:
            return cleaned
    raise VoiceAgentValidationError(field)


def _audio_blob(data: bytes) -> types.Blob:
    return types.Blob(data=data, mime_type=f"audio/pcm;rate={AUDIO_SAMPLE_RATE}")


def _control_message(action: str) -> dict[str, str]:
    return {"type": "control", "action": action}


def _error_message(message: str) -> dict[str, str]:
    return {"type": "error", "message": message}


def _status_message(status: str) -> dict[str, str]:
    return {"type": "status", "status": status}


def _parse_client_message(raw_text: str) -> dict[str, Any] | None:
    try:
        payload = json.loads(raw_text)
    except json.JSONDecodeError:
        return None
    return payload if isinstance(payload, dict) else None


def _should_clear_buffer(server_content: types.LiveServerContent) -> bool:
    return bool(server_content.turn_complete or server_content.interrupted)


def _extract_audio_parts(
    server_content: types.LiveServerContent,
) -> list[bytes]:
    if server_content.model_turn is None:
        return []
    audio_chunks: list[bytes] = []
    parts = server_content.model_turn.parts or []
    for part in parts:
        inline_data = part.inline_data
        if inline_data and isinstance(inline_data.data, (bytes, bytearray)):
            audio_chunks.append(bytes(inline_data.data))
    return audio_chunks


def _build_tool_responses(
    *,
    function_calls: list[types.FunctionCall],
    voice_profile_id: int | None,
    error_message: str | None,
) -> list[types.FunctionResponse]:
    responses: list[types.FunctionResponse] = []
    for call in function_calls:
        response_payload: dict[str, object]
        if error_message is not None:
            response_payload = {"error": error_message}
        elif voice_profile_id is not None:
            response_payload = {
                "status": "saved",
                "voice_profile_id": voice_profile_id,
            }
        else:
            response_payload = {"status": "saved"}
        responses.append(
            types.FunctionResponse(
                id=call.id,
                name=call.name,
                response=response_payload,
            )
        )
    return responses


async def _save_user_info(
    *,
    session: AsyncSession,
    user_id: int,
    args: dict[str, object],
) -> int:
    weight = _coerce_text(args.get("weight"), "weight")
    height = _coerce_text(args.get("height"), "height")
    activity_level = _coerce_text(args.get("activity_level"), "activity_level")
    goal = _coerce_text(args.get("goal"), "goal")
    service = VoiceProfileService(session)
    profile = await service.upsert_for_user(
        user_id=user_id,
        weight=weight,
        height=height,
        activity_level=activity_level,
        goal=goal,
    )
    return int(profile.id)


async def _handle_tool_calls(
    *,
    session: AsyncSession,
    user_id: int,
    tool_call: types.LiveServerToolCall,
) -> list[types.FunctionResponse]:
    function_calls = tool_call.function_calls or []
    if not function_calls:
        return []
    for call in function_calls:
        if call.name != "save_user_info":
            return _build_tool_responses(
                function_calls=function_calls,
                voice_profile_id=None,
                error_message="Unknown tool call.",
            )
        if not isinstance(call.args, dict):
            return _build_tool_responses(
                function_calls=function_calls,
                voice_profile_id=None,
                error_message="Invalid tool arguments.",
            )
        try:
            profile_id = await _save_user_info(
                session=session,
                user_id=user_id,
                args=call.args,
            )
        except ValueError as exc:
            return _build_tool_responses(
                function_calls=function_calls,
                voice_profile_id=None,
                error_message=str(exc),
            )
        return _build_tool_responses(
            function_calls=function_calls,
            voice_profile_id=profile_id,
            error_message=None,
        )
    return []


async def _forward_client_audio(
    socket: WebSocket,
    live_session: GeminiLiveSession,
    stop_event: asyncio.Event,
) -> None:
    while not stop_event.is_set():
        try:
            event = await socket.receive()
        except WebSocketDisconnect:
            stop_event.set()
            return

        if event.get("type") == "websocket.disconnect":
            stop_event.set()
            return

        audio_bytes = event.get("bytes")
        if isinstance(audio_bytes, (bytes, bytearray)):
            try:
                await live_session.send_realtime_input(audio=_audio_blob(audio_bytes))
            except (errors.APIError, RuntimeError):
                logger.exception("Failed to send audio to Gemini")
                stop_event.set()
                return
            continue

        text_data = event.get("text")
        if not isinstance(text_data, str):
            continue
        payload = _parse_client_message(text_data)
        if payload is None:
            continue
        message_type = payload.get("type")
        if message_type == "control" and payload.get("action") == "clear_buffer":
            await live_session.send_realtime_input(activity_start=types.ActivityStart())
            continue
        if message_type == "vad":
            event_type = payload.get("event")
            if event_type == "start":
                await live_session.send_realtime_input(
                    activity_start=types.ActivityStart()
                )
            elif event_type == "end":
                await live_session.send_realtime_input(activity_end=types.ActivityEnd())


async def _forward_gemini_audio(
    socket: WebSocket,
    live_session: GeminiLiveSession,
    session: AsyncSession,
    user_id: int,
    stop_event: asyncio.Event,
) -> None:
    async for message in live_session.receive():
        if stop_event.is_set():
            return
        if message.server_content is not None:
            for chunk in _extract_audio_parts(message.server_content):
                try:
                    await socket.send_bytes(chunk)
                except WebSocketDisconnect:
                    stop_event.set()
                    return
            if _should_clear_buffer(message.server_content):
                try:
                    await socket.send_json(_control_message("clear_buffer"))
                except WebSocketDisconnect:
                    stop_event.set()
                    return

        if message.tool_call is None:
            continue
        tool_responses = await _handle_tool_calls(
            session=session,
            user_id=user_id,
            tool_call=message.tool_call,
        )
        if tool_responses:
            await live_session.send_tool_response(function_responses=tool_responses)


@websocket(path="/ws/chat")
async def voice_chat_socket(socket: WebSocket) -> None:
    await socket.accept()
    token = _extract_token(socket)
    if not token:
        await socket.send_json(_error_message("Unauthorized"))
        await socket.close(code=4401)
        return
    user_id = _decode_user_id(token)
    if user_id is None:
        await socket.send_json(_error_message("Unauthorized"))
        await socket.close(code=4401)
        return

    config = socket.app.state.get("alchemy_config")
    if config is None or not hasattr(config, "get_session"):
        await socket.send_json(_error_message("Database not available."))
        await socket.close(code=1011)
        return

    async with config.get_session() as db_session:
        user = await db_session.get(UserModel, user_id)
        if user is None or not user.is_active:
            await socket.send_json(_error_message("Unauthorized"))
            await socket.close(code=4401)
            return

        client = genai.Client(api_key=settings.gemini_api_key)
        stop_event = asyncio.Event()
        try:
            async with client.aio.live.connect(
                model=MODEL_NAME, config=_build_live_config()
            ) as live_session:
                await socket.send_json(_status_message("connected"))
                async with asyncio.TaskGroup() as task_group:
                    task_group.create_task(
                        _forward_client_audio(socket, live_session, stop_event)
                    )
                    task_group.create_task(
                        _forward_gemini_audio(
                            socket,
                            live_session,
                            db_session,
                            user.id,
                            stop_event,
                        )
                    )
        except WebSocketDisconnect:
            stop_event.set()
        except (errors.APIError, RuntimeError):
            logger.exception("Live session terminated with an error")
            if socket.connection_state != "closed":
                await socket.send_json(_error_message("Session error."))
                await socket.close(code=1011)
