
import zipfile
import os
import shutil

def create_update_package(version="v0.3.8"):
    package_name = f"GuankuLLM_Update_{version}.zip"
    
    files_to_package = [
        # Backend Hotfixes
        "backend/app/api/editor.py",
        "backend/app/models/editor.py",
        
        # Deployment Scripts
        "UPDATE_LOG.md",
        "DEPLOY_INSTRUCTIONS_v0.3.8.txt"
    ]
    
    with zipfile.ZipFile(package_name, 'w', zipfile.ZIP_DEFLATED) as zipf:
        for file_path in files_to_package:
            if os.path.isfile(file_path):
                zipf.write(file_path, file_path)
            elif os.path.isdir(file_path):
                for root, dirs, files in os.walk(file_path):
                    for file in files:
                        abs_path = os.path.join(root, file)
                        rel_path = os.path.relpath(abs_path, ".")
                        zipf.write(abs_path, rel_path)
                        
    print(f"Package created: {package_name}")

if __name__ == "__main__":
    create_update_package()
