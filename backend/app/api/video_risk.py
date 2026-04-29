from typing import List
from fastapi import APIRouter, Depends, HTTPException, UploadFile, File, BackgroundTasks
from sqlmodel import Session
from app.database import get_session
from app.models.video_risk import VideoRiskAnalysis, VideoRiskFrame
from app.services import video_risk_service

router = APIRouter()

@router.post("/upload", response_model=VideoRiskAnalysis)
def upload_video(
    background_tasks: BackgroundTasks,
    file: UploadFile = File(...),
    session: Session = Depends(get_session)
):
    import os
    import shutil
    
    file_path = os.path.join(video_risk_service.UPLOAD_DIR, file.filename)
    with open(file_path, "wb") as buffer:
        shutil.copyfileobj(file.file, buffer)
        
    analysis = video_risk_service.create_analysis(session, file_path, file.filename)
    
    # Trigger analysis in background
    background_tasks.add_task(video_risk_service.perform_analysis, session, analysis.id)
    
    return analysis

@router.get("/analyses", response_model=List[VideoRiskAnalysis])
def list_analyses(session: Session = Depends(get_session)):
    return video_risk_service.get_all_analyses(session)

@router.get("/analyses/{analysis_id}", response_model=VideoRiskAnalysis)
def get_analysis(analysis_id: int, session: Session = Depends(get_session)):
    analysis = session.get(VideoRiskAnalysis, analysis_id)
    if not analysis:
        raise HTTPException(status_code=404, detail="Analysis not found")
    return analysis

@router.get("/analyses/{analysis_id}/frames", response_model=List[VideoRiskFrame])
def get_analysis_frames(analysis_id: int, session: Session = Depends(get_session)):
    analysis = session.get(VideoRiskAnalysis, analysis_id)
    if not analysis:
        raise HTTPException(status_code=404, detail="Analysis not found")
    return analysis.frames
