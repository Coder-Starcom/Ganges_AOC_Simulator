"""Additive research and digital-twin endpoints.

These routes sit alongside the existing game API and never mutate game sessions.
Simulation runs are batch-completed before they are returned; optimisation runs
in a single background worker and is polled.
"""

from __future__ import annotations

from fastapi import APIRouter, Query
from fastapi.responses import JSONResponse, Response
from pydantic import BaseModel, Field

from research import dashboard

router = APIRouter(prefix="/api/research", tags=["research"])


def research_error_handler(_request, exc: dashboard.ResearchError):
    return JSONResponse(status_code=exc.status_code, content={"detail": str(exc)})


class RunRequest(BaseModel):
    scenario_id: str = Field(min_length=1)
    seed: int | None = Field(default=None, ge=0, le=2**32 - 1)
    demand_intensity: float | None = Field(default=None, gt=0, le=10)
    starting_capital_inr: float | None = Field(default=None, ge=0)
    facility_units: dict[str, int] | None = None
    check_in_cv: float | None = Field(default=None, ge=0, le=5)
    security_cv: float | None = Field(default=None, ge=0, le=5)
    label: str | None = Field(default=None, max_length=80)


class OptimisationRequest(BaseModel):
    scenario_id: str = Field(min_length=1)
    seed: int | None = Field(default=None, ge=0, le=2**32 - 1)
    demand_intensity: float | None = Field(default=None, gt=0, le=10)
    facility_units: dict[str, int] | None = None
    budget_override: float | None = Field(default=None, ge=0)
    beam_width: int = Field(default=2, ge=1, le=3)
    max_depth: int = Field(default=6, ge=0, le=8)
    search_seed: int | None = Field(default=None, ge=0, le=2**32 - 1)
    evaluation_seeds: list[int] | None = Field(default=None, max_length=5)


@router.get("/scenarios")
def scenarios() -> list[dict]:
    return dashboard.list_scenarios()


@router.get("/scenarios/{scenario_id}")
def scenario(scenario_id: str) -> dict:
    return dashboard.scenario_detail(scenario_id)


@router.get("/runs")
def runs() -> list[dict]:
    return dashboard.list_runs()


@router.post("/runs", status_code=201)
def create_run(payload: RunRequest) -> dict:
    return dashboard.create_run(
        payload.scenario_id,
        seed=payload.seed,
        demand_intensity=payload.demand_intensity,
        starting_capital_inr=payload.starting_capital_inr,
        facility_units=payload.facility_units,
        check_in_cv=payload.check_in_cv,
        security_cv=payload.security_cv,
        label=payload.label,
    )


@router.get("/runs/{run_id}")
def run(run_id: str) -> dict:
    return dashboard.get_run(run_id)


@router.get("/runs/{run_id}/twin")
def twin(run_id: str) -> dict:
    return dashboard.get_twin(run_id)


@router.get("/runs/{run_id}/export")
def export_run(
    run_id: str, format: str = Query(default="json", pattern="^(json|csv)$")
) -> Response:
    content, media_type, filename = dashboard.export_run(run_id, format)
    return Response(
        content=content,
        media_type=media_type,
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


@router.get("/experiments")
def experiments() -> list[dict]:
    return dashboard.list_experiments()


@router.get("/experiments/{experiment_id}")
def experiment(experiment_id: str) -> dict:
    return dashboard.get_experiment(experiment_id)


@router.get("/experiments/{experiment_id}/export")
def export_experiment(
    experiment_id: str, format: str = Query(default="json", pattern="^(json|csv)$")
) -> Response:
    content, media_type, filename = dashboard.export_experiment(experiment_id, format)
    return Response(
        content=content,
        media_type=media_type,
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


@router.get("/optimisations")
def optimisations() -> list[dict]:
    return dashboard.jobs.list()


@router.post("/optimisations", status_code=202)
def optimise(payload: OptimisationRequest) -> dict:
    return dashboard.jobs.submit_optimisation(
        payload.scenario_id,
        seed=payload.seed,
        demand_intensity=payload.demand_intensity,
        facility_units=payload.facility_units,
        budget_override=payload.budget_override,
        beam_width=payload.beam_width,
        max_depth=payload.max_depth,
        search_seed=payload.search_seed,
        evaluation_seeds=payload.evaluation_seeds,
    )


@router.get("/optimisations/{job_id}")
def optimisation(job_id: str) -> dict:
    return dashboard.jobs.get(job_id)


@router.post("/optimisations/{job_id}/materialise", status_code=201)
def materialise(job_id: str) -> dict:
    return dashboard.jobs.materialise(job_id)


@router.get("/catalog")
def catalog() -> dict:
    return dashboard.get_catalog()
