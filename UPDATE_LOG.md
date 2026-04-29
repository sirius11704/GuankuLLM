# Update Log

## v0.3.12 (2026-03-13)
### Security & UI Update
- **System Settings**: Removed API Key input fields from UI to prevent unauthorized access/modification.
- **Backend Configuration**: Hardcoded API keys in `config.py` for better security and management.
- **Service Layer**: Updated `project_service.py` and `system.py` to use secure configuration instead of database-stored keys.
- **Deployment**: Optimized update package structure for direct `/root/` deployment.

## v0.3.11 (2026-03-12)
### Security Update
- **API Key Security**: Initial implementation of hardcoded API keys.
- **UI Changes**: Hidden sensitive fields in System Settings.

## v0.3.10 (2026-01-22)
### Critical Fixes
- **File Download**: Fixed issue where files were downloaded as HTML/HTM. Added robust path recovery to find files even if path in database is outdated.
- **Project List**: Fixed 500 Internal Server Error in Project List API caused by task validation. Added eager loading and error handling.
- **Editor**: Added validation error logging to debug 422 errors. 
- **Frontend Compatibility**:
  - Fixed deprecated `bordered` prop warnings for Card and TextArea.
  - Fixed deprecated `List` usage warning in SummaryEditor.
  - Fixed deprecated `Alert` `message` prop warning (replaced with `title`).
  - Fixed `Table` rowKey warning.

### Files Changed
- `backend/app/api/projects.py`
- `backend/app/api/knowledge.py`
- `backend/app/models/project.py`
- `backend/app/main.py`
- `frontend/src/components/Editor/SummaryEditor.tsx`
- `frontend/src/components/ProjectList.tsx`
- `frontend/src/components/ProjectDetail.tsx`
- `frontend/src/components/SystemSettings.tsx`
- `frontend/src/components/RiskVideo.tsx`
- `frontend/src/components/Editor/FileCheck.tsx`
