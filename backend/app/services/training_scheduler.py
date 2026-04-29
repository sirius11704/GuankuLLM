import logging
from apscheduler.schedulers.background import BackgroundScheduler
from sqlmodel import Session
from app.database import engine
from app.services.training_service import process_overdue_materials

logger = logging.getLogger(__name__)
TRAINING_SCHEDULER = None

def run_overdue_check():
    logger.info("Running daily overdue training material check...")
    try:
        with Session(engine) as session:
            process_overdue_materials(session)
        logger.info("Overdue check completed.")
    except Exception as e:
        logger.error(f"Error in overdue check: {e}")

def start_training_scheduler():
    global TRAINING_SCHEDULER
    if TRAINING_SCHEDULER is None:
        TRAINING_SCHEDULER = BackgroundScheduler()
        # Run every day at 1:00 AM
        TRAINING_SCHEDULER.add_job(run_overdue_check, 'cron', hour=1, minute=0, id='overdue_training_check', replace_existing=True)
        TRAINING_SCHEDULER.start()
        logger.info("Training Scheduler started (Frequency: Daily at 01:00 AM).")

def stop_training_scheduler():
    global TRAINING_SCHEDULER
    if TRAINING_SCHEDULER:
        TRAINING_SCHEDULER.shutdown()
        TRAINING_SCHEDULER = None
        logger.info("Training Scheduler stopped.")
