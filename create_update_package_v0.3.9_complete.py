
import os
import shutil
import zipfile
import datetime

def create_update_package():
    # Configuration
    VERSION = "v0.3.9_complete"
    ROOT_DIR = os.getcwd()
    DIST_DIR = os.path.join(ROOT_DIR, f"guanku_update_{VERSION}")
    ZIP_NAME = f"guanku_update_{VERSION}.zip"
    
    # Files/Dirs to include (Relative to ROOT_DIR)
    INCLUDE_FILES = [
        # Fix 1: Knowledge Download
        "backend/app/api/knowledge.py",
        
        # Fix 2: Cost Service LLM
        "backend/app/services/cost_service.py",
        "backend/app/api/cost.py",
        
        # Fix 3: Editor Save 422 & Key Warning
        "frontend/src/components/Editor/SummaryEditor.tsx",
        
        # Enhancement: Editor LLM (Previously done)
        "backend/app/services/editor_service.py",
        "backend/app/api/editor.py",
        
        # Models (Just in case)
        "backend/app/models/editor.py",
        
        # Logs & Instructions
        "UPDATE_LOG.md",
        f"DEPLOY_INSTRUCTIONS_{VERSION}.txt"
    ]
    
    print(f"Start creating update package {VERSION}...")
    
    # 1. Clean previous dist
    if os.path.exists(DIST_DIR):
        shutil.rmtree(DIST_DIR)
    os.makedirs(DIST_DIR)
    
    # 2. Copy files
    for file_path in INCLUDE_FILES:
        src = os.path.join(ROOT_DIR, file_path)
        dst = os.path.join(DIST_DIR, file_path)
        
        if os.path.exists(src):
            os.makedirs(os.path.dirname(dst), exist_ok=True)
            shutil.copy2(src, dst)
            print(f"Copied: {file_path}")
        else:
            print(f"Warning: File not found: {file_path}")
            
    # 3. Create Zip
    print(f"Zipping to {ZIP_NAME}...")
    with zipfile.ZipFile(ZIP_NAME, 'w', zipfile.ZIP_DEFLATED) as zipf:
        for root, dirs, files in os.walk(DIST_DIR):
            for file in files:
                file_path = os.path.join(root, file)
                arcname = os.path.relpath(file_path, DIST_DIR)
                zipf.write(file_path, arcname)
                
    # 4. Cleanup Dist Dir
    shutil.rmtree(DIST_DIR)
    
    print(f"Update package created successfully: {ZIP_NAME}")

if __name__ == "__main__":
    create_update_package()
