"""
AI Learning Assistant & Personalized Doubt Solver API Endpoints
Phase 7 | Feature 43
"""

import uuid
from typing import Literal, Optional
from fastapi import APIRouter, Depends, Header, HTTPException, Query, status
from sqlalchemy.orm import Session

from app.api.v1.endpoints.job_descriptions import (
    _ensure_user_exists,
    _require_user_uuid,
)
from app.api.v1.endpoints.roadmaps import _parse_uuid
from app.database.session import get_db
from app.schemas.learning_assistant import (
    ChatMessageRequest,
    ChatTurnResponse,
    ConversationCreateRequest,
    ConversationDetailResponse,
    ConversationListResponse,
    ConversationUpdateRequest,
    LearningContextResponse,
    LearningMode,
    MessageBookmarkRequest,
    MessageBookmarkResponse,
    SavedLearningListResponse,
)
from app.services.learning_assistant import learning_assistant_service
from app.services.quality_score.ai_evaluator import (
    AIOutputValidationError,
    OllamaUnavailableError,
)

router = APIRouter()


def _optional_uuid(raw_id: Optional[str], label: str) -> Optional[uuid.UUID]:
    if raw_id is None or not str(raw_id).strip():
        return None
    return _parse_uuid(raw_id, label)


@router.get(
    "/context",
    response_model=LearningContextResponse,
    status_code=status.HTTP_200_OK,
    summary="Retrieve integrated candidate, skill gap, roadmap, and progress context",
)
def get_learning_context(
    roadmap_id: Optional[str] = Query(None, description="Optional target roadmap UUID"),
    resume_id: Optional[str] = Query(None, description="Optional target resume UUID"),
    mode: LearningMode = Query("explain", description="Current tutor mode for suggested prompts"),
    user_id: Optional[str] = Query(None, description="Authenticated user UUID"),
    x_user_id: Optional[str] = Header(None, alias="X-User-Id", description="Authenticated user UUID"),
    db: Session = Depends(get_db),
) -> LearningContextResponse:
    user_uuid = _require_user_uuid(user_id=user_id, x_user_id=x_user_id)
    parsed_rm = _optional_uuid(roadmap_id, "roadmap_id")
    parsed_res = _optional_uuid(resume_id, "resume_id")
    try:
        data = learning_assistant_service.get_context(
            db=db,
            user_uuid=user_uuid,
            roadmap_id=parsed_rm,
            resume_id=parsed_res,
            mode=mode,
        )
    except PermissionError as exc:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(exc))
    except LookupError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc))

    return LearningContextResponse(
        success=True,
        message="Learning assistant context retrieved successfully.",
        data=data,
    )


@router.get(
    "/conversations",
    response_model=ConversationListResponse,
    status_code=status.HTTP_200_OK,
    summary="List learning assistant conversations for the authenticated user",
)
def list_conversations(
    user_id: Optional[str] = Query(None),
    x_user_id: Optional[str] = Header(None, alias="X-User-Id"),
    db: Session = Depends(get_db),
) -> ConversationListResponse:
    user_uuid = _require_user_uuid(user_id=user_id, x_user_id=x_user_id)
    items = learning_assistant_service.list_conversations(db=db, user_uuid=user_uuid)
    return ConversationListResponse(
        success=True,
        message="Conversations retrieved successfully.",
        data=items,
        total=len(items),
    )


@router.post(
    "/conversations",
    response_model=ConversationDetailResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Create a new learning assistant conversation",
)
def create_conversation(
    payload: ConversationCreateRequest,
    user_id: Optional[str] = Query(None),
    x_user_id: Optional[str] = Header(None, alias="X-User-Id"),
    db: Session = Depends(get_db),
) -> ConversationDetailResponse:
    user_uuid = _require_user_uuid(user_id=user_id, x_user_id=x_user_id)
    _ensure_user_exists(db, user_uuid)
    if payload.roadmap_id:
        _parse_uuid(payload.roadmap_id, "roadmap_id")

    try:
        detail = learning_assistant_service.create_conversation(
            db=db, user_uuid=user_uuid, payload=payload
        )
    except PermissionError as exc:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(exc))
    except LookupError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc))

    return ConversationDetailResponse(
        success=True,
        message="Conversation created successfully.",
        data=detail,
    )


@router.get(
    "/conversations/{conversation_id}",
    response_model=ConversationDetailResponse,
    status_code=status.HTTP_200_OK,
    summary="Retrieve a conversation with full message history",
)
def get_conversation(
    conversation_id: str,
    user_id: Optional[str] = Query(None),
    x_user_id: Optional[str] = Header(None, alias="X-User-Id"),
    db: Session = Depends(get_db),
) -> ConversationDetailResponse:
    user_uuid = _require_user_uuid(user_id=user_id, x_user_id=x_user_id)
    conv_uuid = _parse_uuid(conversation_id, "conversation_id")
    try:
        detail = learning_assistant_service.get_conversation(
            db=db, conversation_id=conv_uuid, user_uuid=user_uuid
        )
    except PermissionError as exc:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(exc))

    if not detail:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Conversation not found: {conversation_id}",
        )
    return ConversationDetailResponse(
        success=True,
        message="Conversation retrieved successfully.",
        data=detail,
    )


@router.patch(
    "/conversations/{conversation_id}",
    response_model=ConversationDetailResponse,
    status_code=status.HTTP_200_OK,
    summary="Update conversation title, mode, difficulty, or roadmap",
)
def update_conversation(
    conversation_id: str,
    payload: ConversationUpdateRequest,
    user_id: Optional[str] = Query(None),
    x_user_id: Optional[str] = Header(None, alias="X-User-Id"),
    db: Session = Depends(get_db),
) -> ConversationDetailResponse:
    user_uuid = _require_user_uuid(user_id=user_id, x_user_id=x_user_id)
    conv_uuid = _parse_uuid(conversation_id, "conversation_id")
    if payload.roadmap_id:
        _parse_uuid(payload.roadmap_id, "roadmap_id")

    try:
        detail = learning_assistant_service.update_conversation(
            db=db, conversation_id=conv_uuid, user_uuid=user_uuid, payload=payload
        )
    except PermissionError as exc:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(exc))
    except LookupError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc))

    if not detail:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Conversation not found: {conversation_id}",
        )
    return ConversationDetailResponse(
        success=True,
        message="Conversation updated successfully.",
        data=detail,
    )


@router.post(
    "/conversations/{conversation_id}/clear",
    response_model=ConversationDetailResponse,
    status_code=status.HTTP_200_OK,
    summary="Clear all messages inside an existing conversation",
)
def clear_conversation(
    conversation_id: str,
    user_id: Optional[str] = Query(None),
    x_user_id: Optional[str] = Header(None, alias="X-User-Id"),
    db: Session = Depends(get_db),
) -> ConversationDetailResponse:
    user_uuid = _require_user_uuid(user_id=user_id, x_user_id=x_user_id)
    conv_uuid = _parse_uuid(conversation_id, "conversation_id")
    try:
        detail = learning_assistant_service.clear_conversation(
            db=db, conversation_id=conv_uuid, user_uuid=user_uuid
        )
    except PermissionError as exc:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(exc))

    if not detail:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Conversation not found: {conversation_id}",
        )
    return ConversationDetailResponse(
        success=True,
        message="Conversation cleared successfully.",
        data=detail,
    )


@router.delete(
    "/conversations/{conversation_id}",
    status_code=status.HTTP_200_OK,
    summary="Delete a conversation and all of its messages",
)
def delete_conversation(
    conversation_id: str,
    user_id: Optional[str] = Query(None),
    x_user_id: Optional[str] = Header(None, alias="X-User-Id"),
    db: Session = Depends(get_db),
):
    user_uuid = _require_user_uuid(user_id=user_id, x_user_id=x_user_id)
    conv_uuid = _parse_uuid(conversation_id, "conversation_id")
    try:
        deleted = learning_assistant_service.delete_conversation(
            db=db, conversation_id=conv_uuid, user_uuid=user_uuid
        )
    except PermissionError as exc:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(exc))

    if not deleted:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Conversation not found: {conversation_id}",
        )
    return {"success": True, "message": "Conversation deleted successfully."}


def _handle_chat_turn(
    db: Session,
    user_uuid: uuid.UUID,
    payload: ChatMessageRequest,
    conversation_id: Optional[uuid.UUID] = None,
) -> ChatTurnResponse:
    if payload.roadmap_id:
        _parse_uuid(payload.roadmap_id, "roadmap_id")
    if payload.source_message_id:
        _parse_uuid(payload.source_message_id, "source_message_id")
    if payload.conversation_id:
        _parse_uuid(payload.conversation_id, "conversation_id")

    try:
        turn_data = learning_assistant_service.send_message(
            db=db,
            user_uuid=user_uuid,
            payload=payload,
            conversation_id=conversation_id,
        )
    except PermissionError as exc:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(exc))
    except LookupError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc))
    except OllamaUnavailableError as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=f"Local Ollama AI service is currently unavailable. Please ensure Ollama is running and retry. ({exc})",
        )
    except AIOutputValidationError as exc:
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail=f"AI model returned an invalid response. Please retry. ({exc})",
        )

    return ChatTurnResponse(
        success=True,
        message="AI tutor response generated successfully.",
        data=turn_data,
    )


@router.post(
    "/chat",
    response_model=ChatTurnResponse,
    status_code=status.HTTP_200_OK,
    summary="Send a message to the AI Learning Assistant (creates a conversation if omitted)",
)
def chat_with_assistant(
    payload: ChatMessageRequest,
    user_id: Optional[str] = Query(None),
    x_user_id: Optional[str] = Header(None, alias="X-User-Id"),
    db: Session = Depends(get_db),
) -> ChatTurnResponse:
    user_uuid = _require_user_uuid(user_id=user_id, x_user_id=x_user_id)
    _ensure_user_exists(db, user_uuid)
    return _handle_chat_turn(db=db, user_uuid=user_uuid, payload=payload)


@router.post(
    "/conversations/{conversation_id}/chat",
    response_model=ChatTurnResponse,
    status_code=status.HTTP_200_OK,
    summary="Send a message within a specific conversation",
)
def chat_in_conversation(
    conversation_id: str,
    payload: ChatMessageRequest,
    user_id: Optional[str] = Query(None),
    x_user_id: Optional[str] = Header(None, alias="X-User-Id"),
    db: Session = Depends(get_db),
) -> ChatTurnResponse:
    user_uuid = _require_user_uuid(user_id=user_id, x_user_id=x_user_id)
    _ensure_user_exists(db, user_uuid)
    conv_uuid = _parse_uuid(conversation_id, "conversation_id")
    return _handle_chat_turn(
        db=db, user_uuid=user_uuid, payload=payload, conversation_id=conv_uuid
    )


@router.patch(
    "/messages/{message_id}/bookmark",
    response_model=MessageBookmarkResponse,
    status_code=status.HTTP_200_OK,
    summary="Bookmark an answer or save an explanation",
)
def update_message_bookmark(
    message_id: str,
    payload: MessageBookmarkRequest,
    user_id: Optional[str] = Query(None),
    x_user_id: Optional[str] = Header(None, alias="X-User-Id"),
    db: Session = Depends(get_db),
) -> MessageBookmarkResponse:
    user_uuid = _require_user_uuid(user_id=user_id, x_user_id=x_user_id)
    msg_uuid = _parse_uuid(message_id, "message_id")
    try:
        updated = learning_assistant_service.update_message_bookmark(
            db=db, message_id=msg_uuid, user_uuid=user_uuid, payload=payload
        )
    except PermissionError as exc:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(exc))

    if not updated:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Message not found: {message_id}",
        )
    return MessageBookmarkResponse(
        success=True,
        message="Message saved state updated successfully.",
        data=updated,
    )


@router.get(
    "/saved",
    response_model=SavedLearningListResponse,
    status_code=status.HTTP_200_OK,
    summary="List saved explanations and bookmarked answers",
)
def list_saved_learning_items(
    kind: Literal["all", "bookmarked", "saved"] = Query("all"),
    user_id: Optional[str] = Query(None),
    x_user_id: Optional[str] = Header(None, alias="X-User-Id"),
    db: Session = Depends(get_db),
) -> SavedLearningListResponse:
    user_uuid = _require_user_uuid(user_id=user_id, x_user_id=x_user_id)
    items = learning_assistant_service.list_saved_items(db=db, user_uuid=user_uuid, kind=kind)
    return SavedLearningListResponse(
        success=True,
        message="Saved learning items retrieved successfully.",
        data=items,
        total=len(items),
    )
