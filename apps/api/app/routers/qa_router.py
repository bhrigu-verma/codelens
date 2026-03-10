"""Q&A router — AI chat over a codebase with streaming SSE."""

from __future__ import annotations

import json
import time

from fastapi import APIRouter, Depends, Header
from fastapi.responses import StreamingResponse
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.core.exceptions import RepositoryNotFoundError, SessionNotFoundError
from app.core.security import decode_token
from app.repositories import RepoRepo, ChatRepo
from app.schemas import (
    AskRequest,
    AskResponse,
    ChatMessageResponse,
    ChatSessionResponse,
)
from app.services.ai_service import stream_answer, answer_code_question
from app.services.rag_service import retrieve, build_prompt_context

router = APIRouter()


def _auth(authorization: str = Header(...)) -> dict:
    return decode_token(authorization.removeprefix("Bearer ").strip())


@router.get("/sessions/{repo_id}", response_model=list[ChatSessionResponse])
async def get_sessions(
    repo_id: str,
    user: dict = Depends(_auth),
    db: AsyncSession = Depends(get_db),
):
    """List all chat sessions for a repository."""
    repo_repo = RepoRepo(db)
    repo = await repo_repo.get_by_id(repo_id)
    if not repo or repo.org_id != user["org"]:
        raise RepositoryNotFoundError()

    chat_repo = ChatRepo(db)
    return await chat_repo.get_sessions_for_repo(repo_id, user["sub"])


@router.post("/ask/{repo_id}")
async def ask_question(
    repo_id: str,
    body: AskRequest,
    user: dict = Depends(_auth),
    db: AsyncSession = Depends(get_db),
):
    """Ask a question about a repository (non-streaming)."""
    repo_repo = RepoRepo(db)
    repo = await repo_repo.get_by_id(repo_id)
    if not repo or repo.org_id != user["org"]:
        raise RepositoryNotFoundError()

    t_retrieval = time.monotonic()
    chunks, retrieval_meta = await retrieve(
        query=body.question,
        org_id=user["org"],
        repo_id=repo_id,
        top_k=body.top_k,
        use_graph=body.use_graph,
    )
    retrieval_ms = round((time.monotonic() - t_retrieval) * 1000)
    context = build_prompt_context(chunks)

    # Fetch chat history
    history: list[dict] = []
    chat_repo = ChatRepo(db)
    session = None
    if body.session_id:
        session = await chat_repo.get_session(body.session_id)
        if session:
            history = [
                {"role": m.role, "content": m.content}
                for m in session.messages[-10:]
            ]

    # Create session if needed
    if not session:
        session = await chat_repo.create_session(
            org_id=user["org"],
            repo_id=repo_id,
            user_id=user["sub"],
            title=body.question[:80],
        )

    t_gen = time.monotonic()
    answer = await answer_code_question(body.question, context, history)
    generation_ms = round((time.monotonic() - t_gen) * 1000)

    sources = [
        {"file_path": c.get("file_path"), "name": c.get("name"), "source": c.get("source")}
        for c in chunks[:5]
    ]

    # Save messages
    await chat_repo.add_message(
        session_id=session.id,
        role="user",
        content=body.question,
        sources=[],
    )
    msg = await chat_repo.add_message(
        session_id=session.id,
        role="assistant",
        content=answer,
        sources=sources,
        retrieval_metadata=retrieval_meta,
    )

    return AskResponse(
        answer=answer,
        session_id=session.id,
        message_id=msg.id,
        sources=sources,
        retrieval_ms=retrieval_ms,
        generation_ms=generation_ms,
    )


@router.post("/stream/{repo_id}")
async def stream_question(
    repo_id: str,
    body: AskRequest,
    user: dict = Depends(_auth),
    db: AsyncSession = Depends(get_db),
):
    """Ask a question with streaming SSE response."""
    repo_repo = RepoRepo(db)
    repo = await repo_repo.get_by_id(repo_id)
    if not repo or repo.org_id != user["org"]:
        raise RepositoryNotFoundError()

    chunks, retrieval_meta = await retrieve(
        query=body.question,
        org_id=user["org"],
        repo_id=repo_id,
        top_k=body.top_k,
        use_graph=body.use_graph,
    )
    context = build_prompt_context(chunks)

    chat_repo = ChatRepo(db)
    session = None
    history: list[dict] = []
    if body.session_id:
        session = await chat_repo.get_session(body.session_id)
        if session:
            history = [
                {"role": m.role, "content": m.content}
                for m in session.messages[-10:]
            ]
    if not session:
        session = await chat_repo.create_session(
            org_id=user["org"],
            repo_id=repo_id,
            user_id=user["sub"],
            title=body.question[:80],
        )

    await chat_repo.add_message(session_id=session.id, role="user", content=body.question, sources=[])

    sources = [
        {"file_path": c.get("file_path"), "name": c.get("name")}
        for c in chunks[:5]
    ]

    async def event_generator():
        # First event: sources + session info
        yield f"data: {json.dumps({'type': 'meta', 'session_id': session.id, 'sources': sources})}\n\n"

        full_answer = []
        async for chunk in stream_answer(body.question, context, history):
            full_answer.append(chunk)
            yield f"data: {json.dumps({'type': 'chunk', 'content': chunk})}\n\n"

        # Save complete answer
        await chat_repo.add_message(
            session_id=session.id,
            role="assistant",
            content="".join(full_answer),
            sources=sources,
            retrieval_metadata=retrieval_meta,
        )
        yield f"data: {json.dumps({'type': 'done'})}\n\n"

    return StreamingResponse(
        event_generator(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )


@router.get("/sessions/{repo_id}/{session_id}/messages", response_model=list[ChatMessageResponse])
async def get_messages(
    repo_id: str,
    session_id: str,
    user: dict = Depends(_auth),
    db: AsyncSession = Depends(get_db),
):
    """Get all messages in a chat session."""
    chat_repo = ChatRepo(db)
    session = await chat_repo.get_session(session_id)
    if not session or session.repo_id != repo_id:
        raise SessionNotFoundError()
    return session.messages
