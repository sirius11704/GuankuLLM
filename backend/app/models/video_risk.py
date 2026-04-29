from typing import Optional, List
from datetime import datetime
from sqlmodel import Field, Relationship, SQLModel

class VideoRiskAnalysisBase(SQLModel):
    video_path: str
    video_filename: str
    status: str = "Pending" # Pending, Processing, Completed, Failed
    
class VideoRiskAnalysis(VideoRiskAnalysisBase, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    created_at: datetime = Field(default_factory=datetime.now)
    processed_at: Optional[datetime] = None
    frames: List["VideoRiskFrame"] = Relationship(back_populates="analysis")

class VideoRiskFrameBase(SQLModel):
    analysis_id: int = Field(foreign_key="videoriskanalysis.id")
    timestamp_seconds: float
    frame_path: str
    risk_description: str
    risk_type: str # e.g. "Safety", "Behavior"
    risk_level: Optional[str] = "Medium" # High, Medium, Low
    suggestion: Optional[str] = None
    
class VideoRiskFrame(VideoRiskFrameBase, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    analysis: Optional[VideoRiskAnalysis] = Relationship(back_populates="frames")
