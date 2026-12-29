# CyberGuard Rover — Final Submission Checklist

Use this checklist right before submitting to the **Cyberwave Builders Program**.

## 1. Public GitHub Repository
- [ ] Create a new **public** GitHub repository (e.g., `cyberguard-rover`).
- [ ] Push only the contents of `cyberguard_rover/` (do **not** push parent folders or unrelated projects).
- [ ] Verify `.gitignore` kept `.env`, API keys, `__pycache__/`, and virtual environments out of the repo.
- [ ] Verify example reports in `reports/` (`inspection_normal*`, `inspection_obstacle_estop*`, `inspection_hazard_alert*`) are visible in the repo.
- [ ] Replace `<YOUR_PUBLIC_REPO_URL>` in `README.md` with your actual GitHub URL.

## 2. Demo Video (Under 3 Minutes)
- [ ] Follow [DEMO_GUIDE.md](DEMO_GUIDE.md) to record a **~2:45** demo (strictly under **3:00**).
- [ ] Show your existing Cyberwave **3D warehouse** and **Safety Inspection Rover**.
- [ ] Show your existing **Warehouse Rover Safety Inspection** workflow (`Manual Trigger` → `Twin Control`) executing.
- [ ] Run `normal`, `obstacle_estop`, and `hazard_alert` in PowerShell and open the generated HTML warehouse maps.
- [ ] Keep narration honest: clearly state that local Python sensor readings are **simulated (`source="simulated"`)** and that live Cyberwave SDK calls require an API key.
- [ ] Upload the video (YouTube Unlisted/Public, Loom, etc.) and replace `[ADD YOUR DEMO VIDEO LINK HERE]` in `README.md`.

## 3. README & Project Description
- [ ] `README.md` renders cleanly on GitHub (including the Mermaid architecture diagram).
- [ ] `PROJECT_SUMMARY.md` matches the final demo results and test count (`12/12` tests passing).
- [ ] Run `python main.py --verify-movement` with Cyberwave Playground open before claiming visible 3D movement in your video/description.
- [ ] No fake APIs, fabricated live sensor claims, or leaked credentials anywhere in the repo.

## 4. Discord `#show-your-build` Post
- [ ] Post in **`#show-your-build`** on the Cyberwave Discord server.
- [ ] Include your assigned **Cohort tag** (double-check the exact tag format in the channel).
- [ ] Include:
  - Short project name & one-line pitch (**CyberGuard Rover**)
  - Public GitHub repository link
  - Demo video link (< 3 minutes)
  - Brief note distinguishing your existing Cyberwave warehouse/workflow from the Python simulated companion

## 5. Official Submission Form
- [ ] Open the Cyberwave Builders Program submission form.
- [ ] Fill in project name, concise description (copy from `PROJECT_SUMMARY.md`), GitHub link, demo video link, and Cohort info.
- [ ] Double-check all links open properly in an incognito browser window before clicking **Submit**.
