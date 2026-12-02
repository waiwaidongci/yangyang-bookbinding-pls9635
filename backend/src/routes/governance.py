from typing import Annotated

from fastapi import APIRouter, Depends, Query

from src.enums import Role
from src.security import current_user, require
from src.schemas.governance import ClaimOrderInput, LotMergeInput, VersionRegisterInput
from src.services import governance


router = APIRouter(prefix="/governance", tags=["Model version governance"])


@router.post("/lot-links")
def add_merge(data: LotMergeInput, user=Depends(require(Role.ANALYST))):
    return governance.add_merge(data, user["id"])


@router.get("/lot-links")
def list_merges(
    limit: Annotated[int, Query(ge=1, le=100)] = 30,
    offset: Annotated[int, Query(ge=0)] = 0,
    _user=Depends(current_user),
):
    return governance.list_merges(limit, offset)


@router.get("/lineage")
def lineage(_user=Depends(current_user)):
    return governance.lineage_view()


@router.post("/versions", status_code=201)
def register_version(data: VersionRegisterInput, user=Depends(require(Role.REVIEWER))):
    return governance.register_version(data, user["id"])


@router.get("/versions")
def list_versions(
    limit: Annotated[int, Query(ge=1, le=100)] = 30,
    offset: Annotated[int, Query(ge=0)] = 0,
    _user=Depends(current_user),
):
    return governance.list_versions(limit, offset)


@router.get("/versions/current")
def current_version(_user=Depends(current_user)):
    return governance.current_version()


@router.post("/versions/{candidate_label}/set-current")
def set_baseline(candidate_label: str, user=Depends(require(Role.REVIEWER))):
    return governance.set_baseline(candidate_label, user["id"])


@router.get("/versions/{candidate_label}/comparison")
def compare(candidate_label: str, _user=Depends(current_user)):
    return governance.compare(candidate_label)


@router.post("/versions/{candidate_label}/promote")
def promote(candidate_label: str, user=Depends(require(Role.REVIEWER))):
    return governance.promote(candidate_label, user["id"])


@router.post("/production-orders", status_code=201)
def claim_order(data: ClaimOrderInput, user=Depends(require(Role.ANALYST))):
    return governance.claim_order(data, user["id"])


@router.get("/production-orders")
def list_orders(
    limit: Annotated[int, Query(ge=1, le=100)] = 30,
    offset: Annotated[int, Query(ge=0)] = 0,
    _user=Depends(current_user),
):
    return governance.list_orders(limit, offset)


@router.get("/production-orders/{shift_key}")
def get_order(shift_key: str, _user=Depends(current_user)):
    return governance.get_order(shift_key)
