import logging

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.engine import Engine

from db.session import get_engine
from schemas.report import OptionsResponse, ReportRequest, ReportResponse
from services.report_service import generate_report, get_options

router = APIRouter()
logger = logging.getLogger(__name__)


@router.get("/options", response_model=OptionsResponse)
def options(engine: Engine = Depends(get_engine)):
    return get_options(engine)


@router.post("/report", response_model=ReportResponse)
def report(payload: ReportRequest, engine: Engine = Depends(get_engine)):
    try:
        return generate_report(payload, engine)
    except HTTPException:
        raise
    except Exception as exc:  # noqa: BLE001
        logger.exception("处理请求失败")
        raise HTTPException(status_code=500, detail=str(exc)) from exc
