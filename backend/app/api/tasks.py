from typing import List, Dict, Any, Optional
from datetime import datetime, timedelta
from fastapi import APIRouter, Depends, HTTPException
from sqlmodel import Session, select
from app.database import get_session
from app.models.project import Task, TaskRead, TaskUpdate
from app.models.user import User

router = APIRouter()

@router.patch("/{task_id}", response_model=TaskRead)
def update_task(task_id: int, task_update: TaskUpdate, session: Session = Depends(get_session)):
    db_task = session.get(Task, task_id)
    if not db_task:
        raise HTTPException(status_code=404, detail="Task not found")
    
    # Check if end_time is changing
    old_end_time = db_task.end_time
    
    task_data = task_update.dict(exclude_unset=True)
    
    # Handle assignee_id update to sync assignee_name
    if "assignee_id" in task_data:
        assignee_id = task_data["assignee_id"]
        if assignee_id:
            user = session.get(User, assignee_id)
            if user:
                db_task.assignee_name = user.full_name
            else:
                pass
        else:
            db_task.assignee_name = None

    # Sync status and is_completed
    if "is_completed" in task_data:
        db_task.status = "Completed" if task_data["is_completed"] else "Pending"
    elif "status" in task_data:
        db_task.is_completed = (task_data["status"] == "Completed")

    for key, value in task_data.items():
        setattr(db_task, key, value)
        
    session.add(db_task)
    session.commit()
    session.refresh(db_task)
    
    # Cascade Update Logic: If end_time changed, shift successors
    if old_end_time and db_task.end_time and db_task.end_time != old_end_time:
        delta = db_task.end_time - old_end_time
        
        # Only proceed if there's a real time shift
        if delta.total_seconds() != 0:
            # Fetch all tasks for this project to build graph
            all_tasks = session.exec(select(Task).where(Task.project_id == db_task.project_id)).all()
            task_map = {t.id: t for t in all_tasks}
            
            # Build successor map: task_id -> list of successor_ids
            successors = {t.id: [] for t in all_tasks}
            for t in all_tasks:
                if t.predecessor_ids:
                    preds = t.predecessor_ids.split(',')
                    for p_id in preds:
                        if p_id.strip():
                            try:
                                pid_int = int(p_id.strip())
                                if pid_int in successors:
                                    successors[pid_int].append(t.id)
                            except:
                                pass
                                
            # BFS to propagate shift
            queue = [db_task.id]
            visited = {db_task.id} # Don't update self again
            
            while queue:
                current_id = queue.pop(0)
                current_successors = successors.get(current_id, [])
                
                for succ_id in current_successors:
                    if succ_id not in visited:
                        succ_task = task_map[succ_id]
                        # Shift start and end
                        if succ_task.start_time:
                            succ_task.start_time += delta
                        if succ_task.end_time:
                            succ_task.end_time += delta
                            
                        session.add(succ_task)
                        visited.add(succ_id)
                        queue.append(succ_id)
            
            session.commit()
            # Refresh original task just in case
            session.refresh(db_task)

    return db_task

@router.delete("/{task_id}")
def delete_task(task_id: int, session: Session = Depends(get_session)):
    db_task = session.get(Task, task_id)
    if not db_task:
        raise HTTPException(status_code=404, detail="Task not found")
    session.delete(db_task)
    session.commit()
    return {"ok": True}
