# PPT Preview Isolation Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Give every generated PPT an unguessable, isolated preview URL that expires and is removed after 30 minutes.

**Architecture:** A small Python manager owns preview directory creation and expiry cleanup. Nginx statically exposes only the manager's preview root under `/ppt/`; Hermes invokes the manager rather than creating a shared development server.

**Tech Stack:** Python standard library, pytest, Nginx, Bash deployment script.

---

### Task 1: Preview manager

**Files:**
- Create: `backend/app/scripts/ppt_preview_manager.py`
- Test: `backend/tests/test_ppt_preview_manager.py`

- [ ] **Step 1: Write failing tests** for `publish_preview(source, root, ttl_seconds, cleanup_runner)` asserting the generated token has no user data, source files are copied under a new token directory, URL is `/ppt/<token>/`, and a cleanup runner receives the exact directory and TTL.
- [ ] **Step 2: Run `pytest backend/tests/test_ppt_preview_manager.py -q`** and confirm import failure because the manager does not exist.
- [ ] **Step 3: Implement** path validation, `secrets.token_urlsafe(24)`, atomic directory creation, `copytree`, and cleanup subprocess scheduling without shell interpolation.
- [ ] **Step 4: Run `pytest backend/tests/test_ppt_preview_manager.py -q`** and confirm all assertions pass.

### Task 2: Hermes and Nginx integration

**Files:**
- Modify: `backend/app/services/unified_hermes_service.py`
- Modify: `hermes/agents.md`
- Modify: `deployment/nginx-guankullm.conf`

- [ ] **Step 1: Update the executive-secretary instructions** to render a deck, publish it with the manager, return the emitted URL, and never launch or kill port 5200.
- [ ] **Step 2: Add an Nginx `/ppt/` alias** restricted to `/var/lib/guanku/ppt-previews/`, with directory listings disabled and missing previews returning 404.
- [ ] **Step 3: Verify syntax** using `python -m py_compile backend/app/services/unified_hermes_service.py backend/app/scripts/ppt_preview_manager.py` and `nginx -t` on the target server.

### Task 3: Deployment and verification

**Files:**
- Create: `deploy_ppt_preview_isolation.sh`

- [ ] **Step 1: Write a deployment script** that backs up changed files, creates the preview root, uploads the manager/configuration, installs the Nginx location, reloads Nginx, and restarts the backend.
- [ ] **Step 2: Run the local pytest suite** and inspect the working-tree diff to ensure unrelated user changes remain untouched.
- [ ] **Step 3: Deploy** with the existing project SSH key to 113.44.113.199.
- [ ] **Step 4: Verify on the server** with `python -m py_compile`, `nginx -t`, two separate sample previews with distinct URLs, HTTP 200 for each, and a short-TTL probe that becomes HTTP 404 after expiry.
