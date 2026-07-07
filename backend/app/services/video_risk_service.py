import os
import cv2
import random
from datetime import datetime
from typing import List, Optional
from sqlmodel import Session, select
from app.models.video_risk import VideoRiskAnalysis, VideoRiskFrame
from app.models.risk import RiskLibraryItem
from app.services.project_service import call_llm_text, call_llm_json

UPLOAD_DIR = "uploads/videos"
FRAME_DIR = "uploads/frames"
os.makedirs(UPLOAD_DIR, exist_ok=True)
os.makedirs(FRAME_DIR, exist_ok=True)

def create_analysis(session: Session, video_path: str, filename: str) -> VideoRiskAnalysis:
    analysis = VideoRiskAnalysis(
        video_path=video_path,
        video_filename=filename,
        status="Pending"
    )
    session.add(analysis)
    session.commit()
    session.refresh(analysis)
    return analysis

def get_analysis(session: Session, analysis_id: int) -> VideoRiskAnalysis:
    return session.get(VideoRiskAnalysis, analysis_id)

def get_all_analyses(session: Session) -> List[VideoRiskAnalysis]:
    return session.exec(select(VideoRiskAnalysis).order_by(VideoRiskAnalysis.created_at.desc())).all()

def perform_analysis(session: Session, analysis_id: int):
    """
    Simulates video analysis using CV2 for frame extraction and LLM for reporting.
    """
    analysis = session.get(VideoRiskAnalysis, analysis_id)
    if not analysis:
        return

    analysis.status = "Processing"
    session.add(analysis)
    session.commit()

    try:
        # Get Risk Library Items to simulate detection against
        # Filter only "Safety" related risks for video analysis simulation
        risks = session.exec(select(RiskLibraryItem).where(RiskLibraryItem.risk_type == "Safety")).all()
        if not risks:
            # Default risks if none in DB (Safety related)
            default_risks = ["未佩戴安全帽", "未佩戴安全绳", "裸土未苫盖"]
        else:
            default_risks = [r.description for r in risks]

        cap = cv2.VideoCapture(analysis.video_path)
        fps = cap.get(cv2.CAP_PROP_FPS)
        if fps == 0: fps = 24 # Fallback
        
        # Simulation Timing Control
        # Initial next check time (randomized start)
        next_check_frame = int(fps * (random.uniform(2, 6))) 
        current_frame = 0
        
        detected_risks = set() # To avoid duplicates as requested
        
        while True:
            ret, frame = cap.read()
            if not ret:
                break
                
            if current_frame >= next_check_frame:
                # Schedule next check (random interval between 3 to 8 seconds)
                next_check_frame = current_frame + int(fps * random.uniform(3, 8))

                # Simulate Visual Detection Scene Description
                # Since the current model (e.g. DeepSeek) might not support direct image input,
                # we simulate a scene description to feed into the LLM along with the Risk Library.
                
                # 20% chance that the scene contains a risk from the library
                scene_description = "施工现场秩序井然，工人佩戴了安全装备，无明显违规行为。"
                simulated_risk = None
                
                if random.random() < 0.2:
                    simulated_risk = random.choice(default_risks)
                    scene_description = f"监控画面显示：{simulated_risk}。"
                
                timestamp = current_frame / fps
                
                # Save Frame regardless of risk (or maybe only if risk detected? User said 'every 5 seconds screenshot')
                # But to save space, let's only save if we are going to report it, OR save it for the LLM to 'see' (conceptually)
                frame_filename = f"frame_{analysis_id}_{int(timestamp)}.jpg"
                frame_path = os.path.join(FRAME_DIR, frame_filename)
                cv2.imwrite(frame_path, frame)
                
                # Use LLM to analyze the scene against the risk library
                prompt = f"""
                你是一个安全监控系统的智能分析核心。
                
                【风险库标准】：
                {', '.join(default_risks)}
                
                【当前画面描述】：
                {scene_description}
                
                请判断当前画面是否触发了风险库中的任何一项风险。
                
                如果触发风险，请返回JSON格式：
                {{
                    "detected": true,
                    "risk_type": "触发的风险库条目名称",
                    "description": "极简问题描述（5字以内）",
                    "level": "风险等级 (High, Medium, Low)",
                    "suggestion": "极简建议措施（5字以内）"
                }}
                
                如果未触发风险，请返回JSON格式：
                {{
                    "detected": false
                }}
                """
                system_prompt = "你是一个安全风险评估专家。请基于风险库和画面描述进行严格判断，输出必须极其精简，问题描述和建议措施均严格限制在5个汉字以内，不要使用标点符号。"
                
                try:
                    result = call_llm_json(
                        prompt,
                        system_prompt,
                        current_user=None,
                        session=session,
                        usage_description="视频风险识别分析",
                        lobster_agent="project_planner",
                    )
                    
                    if result and result.get('detected') is True:
                        risk_desc = result.get('risk_type', 'Unknown Risk')
                        
                        # Avoid duplicate reporting of the same risk type (optional, based on requirement)
                        if risk_desc not in detected_risks:
                            risk_frame = VideoRiskFrame(
                                analysis_id=analysis.id,
                                timestamp_seconds=timestamp,
                                frame_path=frame_path,
                                risk_description=result.get('description', f"检测到{risk_desc}"),
                                risk_type=risk_desc, # Use the detected risk name as type
                                risk_level=result.get('level', 'Medium'),
                                suggestion=result.get('suggestion', '请立即整改')
                            )
                            session.add(risk_frame)
                            detected_risks.add(risk_desc)
                            
                except Exception as e:
                    print(f"LLM analysis failed: {e}")
            
            current_frame += 1
            
        cap.release()
        
        analysis.status = "Completed"
        analysis.processed_at = datetime.now()
        session.add(analysis)
        session.commit()
        
    except Exception as e:
        print(f"Analysis failed: {e}")
        analysis.status = "Failed"
        session.add(analysis)
        session.commit()
