"""Authenticated infrastructure task endpoints."""

from typing import Annotated

from botocore.exceptions import BotoCoreError, ClientError
from fastapi import APIRouter, Depends, HTTPException

from buyer.adapters.agentcore_client import AgentCoreUnavailableError
from buyer.adapters.seller_client import SellerUnavailableError
from buyer.api.company import require_principal
from buyer.core.config import Settings, get_settings
from buyer.models.analysis import AnalysisRequest
from buyer.models.contracts import ContractValidationError
from buyer.models.identity import Principal
from buyer.models.task import Task, TaskCreateRequest
from buyer.repositories.tasks import (
    DynamoTaskRepository,
    TaskConflictError,
    TaskTooLargeError,
    TaskUnavailableError,
)
from buyer.services.analysis_provider import (
    AnalysisProvider,
    create_analysis_provider,
)
from buyer.services.tasks import TaskNotFoundError, TaskService

router = APIRouter(prefix="/tasks", tags=["Tasks"])


def get_task_service(
    settings: Annotated[Settings, Depends(get_settings)],
) -> TaskService:
    try:
        repository = DynamoTaskRepository.from_settings(settings)
    except (TaskUnavailableError, BotoCoreError, ClientError) as exc:
        raise HTTPException(
            status_code=503,
            detail="Task storage unavailable.",
        ) from exc

    return TaskService(repository)


def get_analysis_service(
    settings: Annotated[Settings, Depends(get_settings)],
) -> AnalysisProvider:
    try:
        return create_analysis_provider(settings)
    except AgentCoreUnavailableError as exc:
        raise HTTPException(
            status_code=503,
            detail="Analysis runtime unavailable.",
        ) from exc


@router.post("", response_model=Task, status_code=201)
def create_task(
    payload: TaskCreateRequest,
    principal: Annotated[Principal, Depends(require_principal)],
    tasks: Annotated[TaskService, Depends(get_task_service)],
    analyzer: Annotated[
        AnalysisProvider,
        Depends(get_analysis_service),
    ],
) -> Task:
    request = AnalysisRequest.model_validate(payload.model_dump(exclude={"resource_id"}))

    try:
        analysis = analyzer.analyze(request)

        return tasks.create(
            principal=principal,
            resource_id=payload.resource_id,
            request=request,
            analysis=analysis,
        )

    except ContractValidationError as exc:
        raise HTTPException(
            status_code=422,
            detail=str(exc),
        ) from exc

    except AgentCoreUnavailableError as exc:
        raise HTTPException(
            status_code=503,
            detail="Analysis runtime unavailable.",
        ) from exc

    except SellerUnavailableError as exc:
        raise HTTPException(
            status_code=503,
            detail="Seller catalog unavailable.",
        ) from exc

    except TaskUnavailableError as exc:
        raise HTTPException(
            status_code=503,
            detail="Task storage unavailable.",
        ) from exc

    except TaskTooLargeError as exc:
        raise HTTPException(
            status_code=413,
            detail="Task exceeds the storage size limit.",
        ) from exc

    except TaskConflictError as exc:
        raise HTTPException(
            status_code=409,
            detail="Task creation conflict.",
        ) from exc


@router.get("/{task_id}", response_model=Task)
def get_task(
    task_id: str,
    principal: Annotated[Principal, Depends(require_principal)],
    tasks: Annotated[TaskService, Depends(get_task_service)],
) -> Task:
    try:
        return tasks.get(principal, task_id)

    except TaskNotFoundError as exc:
        raise HTTPException(
            status_code=404,
            detail="Task not found.",
        ) from exc

    except TaskUnavailableError as exc:
        raise HTTPException(
            status_code=503,
            detail="Task storage unavailable.",
        ) from exc
