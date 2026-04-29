
import zipfile
import os
import shutil

def create_update_package(version="v0.3.10"):
    package_name = f"GuankuLLM_Update_{version}.zip"
    
    files_to_package = [
        "backend/app/api/projects.py",
        "backend/app/api/knowledge.py",
        "backend/app/models/project.py",
        "backend/app/main.py",
        "frontend/src/components/Editor/SummaryEditor.tsx",
        "frontend/src/components/ProjectList.tsx",
        "frontend/src/components/ProjectDetail.tsx",
        "frontend/src/components/SystemSettings.tsx",
        "frontend/src/components/RiskVideo.tsx",
        "frontend/src/components/Editor/FileCheck.tsx",
        "UPDATE_LOG.md",
        "DEPLOY_INSTRUCTIONS_v0.3.10.txt"
    ]
    
    with zipfile.ZipFile(package_name, 'w', zipfile.ZIP_DEFLATED) as zipf:
        for file_path in files_to_package:
            if os.path.isfile(file_path):
                zipf.write(file_path, file_path)
            else:
                print(f"Warning: File not found: {file_path}")
                        
    print(f"Package created: {package_name}")

if __name__ == "__main__":
    create_update_package()
