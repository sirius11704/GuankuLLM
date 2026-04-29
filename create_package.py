import os
import zipfile
import shutil

def create_deploy_package():
    output_filename = "GuankuLLM_Deploy.zip"
    
    # Files/Dirs to include
    includes = [
        'backend',
        'frontend/dist',
        'deployment',
        'uploads',
        'README.md',
        'UserOperationGuide.md',
        'README_DEPLOY.txt',
        'app.db',
        'consulting.db',
        'consulting_v2.db',
        'engineering_assistant.db',
        'test_evaluation.db'
    ]
    
    # Patterns to exclude
    excludes = [
        '__pycache__',
        '.venv',
        'venv',
        '.git',
        '.idea',
        'node_modules',
        '.DS_Store'
    ]

    print(f"Creating {output_filename}...")
    
    with zipfile.ZipFile(output_filename, 'w', zipfile.ZIP_DEFLATED) as zipf:
        for item in includes:
            if os.path.isfile(item):
                zipf.write(item, item)
            elif os.path.isdir(item):
                for root, dirs, files in os.walk(item):
                    # Filter out excluded dirs
                    dirs[:] = [d for d in dirs if d not in excludes]
                    
                    for file in files:
                        if file in excludes or file.endswith('.pyc'):
                            continue
                        
                        file_path = os.path.join(root, file)
                        # Archive name should be relative to project root
                        # But since we run this from root, file_path is already relative
                        zipf.write(file_path, file_path)
    
    print("Done!")

if __name__ == "__main__":
    create_deploy_package()
