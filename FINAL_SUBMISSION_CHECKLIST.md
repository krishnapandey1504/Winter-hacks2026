# BlanketRun — Final Winter Hacks 2026 Submission Checklist

Status legend:
- **VERIFIED** — Directly inspected and confirmed on this workspace.
- **NEEDS ACTION** — External or manual action required from the team before submitting.
- **NOT APPLICABLE** — Not required for local hackathon submission.

| # | Item | Status | Details / Evidence |
| --- | --- | --- | --- |
| 1 | Public GitHub URL | **NEEDS ACTION** | Git is not initialized in `blanketrun/` yet; no GitHub remote exists. Create a public GitHub repo and push using the commands in the final report. |
| 2 | Repository access verification | **NEEDS ACTION** | Once pushed, open the GitHub URL in an incognito browser to confirm judges can view it publicly without login. |
| 3 | README completeness | **VERIFIED** | [README.md](README.md) includes problem, solution, features, 7 embedded screenshots (`docs/screenshots/`), stack, architecture, AWS explanation, setup/run/test steps, AI disclosure, limitations, and video/team placeholders. |
| 4 | Submission write-up | **VERIFIED** | [SUBMISSION.md](SUBMISSION.md) covers title, problem, solution, innovation, verified AWS usage, impact, challenges, and AI disclosure. |
| 5 | AWS template & handler verification | **VERIFIED** | [template.yaml](template.yaml) passed PyYAML + CloudFormation tag validation, isolated `CodeUri: backend/`, handler import, and 27-event / 23-path route parity via [validate_template.py](scripts/validate_template.py). |
| 6 | Actual `sam local start-api` execution | **NEEDS ACTION** | `sam` CLI is not installed and Docker Desktop daemon is stopped on this machine. Run `.\scripts\start_sam_local.ps1` on a host with SAM CLI + Docker if judges require container-verified logs. |
| 7 | AWS cloud deployment | **NOT APPLICABLE** | Explicitly excluded per constraints (no AWS account or access keys required). Do not claim AWS deployment. |
| 8 | Team registration | **NEEDS ACTION** | Verify all team members are officially registered on the Winter Hacks 2026 platform and replace placeholders in `README.md`. |
| 9 | Student verification | **NEEDS ACTION** | External organizer requirement — verify student status/IDs directly on the hackathon portal. |
| 10 | YouTube video URL | **NEEDS ACTION** | Record the demo using [DEMO_SCRIPT.md](DEMO_SCRIPT.md), upload to YouTube, and replace the placeholder in `README.md`. |
| 11 | Video accessibility | **NEEDS ACTION** | Set the uploaded video to **Public** or **Unlisted** (not Private) and confirm playback in an incognito window. |
| 12 | AI disclosure | **VERIFIED** | [docs/AI_DISCLOSURE.md](docs/AI_DISCLOSURE.md) and sections in `README.md` and `SUBMISSION.md` disclose Google Antigravity and AI-generated editorial images. |
| 13 | Official submission form | **NEEDS ACTION** | Submit GitHub URL, YouTube URL, write-up, and team details on the official Winter Hacks 2026 portal. |
| 14 | Submission confirmation | **NEEDS ACTION** | Save the confirmation screenshot or email after completing the official submission form. |
