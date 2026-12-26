"""Authenticate and resolve all selections before starting the graph."""
from fastapi import APIRouter
from langsmith import tracing_context

from app import documents, rag_ai, specialists
from app.agent_graph import run_graph
from app.agent_types import Context, Request, Result
from app.tracker import ApiError, Auth, rows, unauthorized, unavailable

router = APIRouter(prefix="/api/v1/agents")


@router.post("/run")
async def run(body: Request, auth: Auth) -> Result:
    if not auth.nonanonymous:
        raise unauthorized()
    async with documents.budget(auth.user.id, "match"):
        application = (await rows(auth, "GET", body.application_id))[0]
        if application.id != body.application_id:
            raise unavailable()
        doc = None
        if body.document_id:
            doc = documents.Document.model_validate(await documents.metadata(auth, body.document_id))
        context = Context(
            mode=body.mode, document=doc,
            application=application.model_copy(update={"notes": None, "source_url": None}),
        )

        async def career(snapshot: Context):
            return await specialists.career(snapshot, auth)

        try:
            with tracing_context(enabled=False), rag_ai.workflow_budget():
                result = await run_graph(context, career, specialists.interview, specialists.application)
        except (ApiError, TimeoutError):
            raise
        except Exception:
            # Graph exceptions can include private input or partial agent output.
            raise rag_ai.invalid_output() from None

        if doc:
            await documents.metadata(auth, doc.id)
        current = (await rows(auth, "GET", application.id))[0]
        if current.id != application.id or current.updated_at != application.updated_at:
            raise ApiError(409, "stale_application", "The posting changed. Refresh before retrying.")
        return result
