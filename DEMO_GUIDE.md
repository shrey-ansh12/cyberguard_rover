# CyberGuard Rover — Final Demo Recording Guide (2:45 Total)

A crisp, beginner-friendly recording checklist for the **Cyberwave Builders Program** submission.

> **Honesty Rule for Voiceover & Captions:** Always describe the Python patrol, obstacle ray-casts, thermal hazard, and E-Stop as **local companion simulation (`source="simulated"`)** designed to pair with your existing Cyberwave workspace. Do **not** claim simulated sensors are live Cyberwave sensor streams or that live SDK control has been executed unless you personally configure your API key and verify it live.

---

## Pre-Recording Setup (Do This Before Hitting Record)

1. Open **Cyberwave** in your browser with two tabs ready:
   - **Tab 1:** Your 3D industrial warehouse showing the **Safety Inspection Rover**.
   - **Tab 2:** Your **Warehouse Rover Safety Inspection** workflow (`Manual Trigger` → `Twin Control`).
2. Open **Windows PowerShell** with large readable text (font size 16–18) and run:
   ```powershell
   cd c:\Users\shrey\Downloads\yt\cyberguard_rover
   python -m unittest discover -s tests -v
   cls
   ```
3. Close unrelated desktop notifications and keep your browser window + PowerShell window side-by-side (or ready for quick `Alt+Tab`).
4. Make sure you are **not** showing any API tokens or secrets on screen.

---

## Recording Timeline & Checklist (Under 3 Minutes)

| Timestamp | Segment | What to Show on Screen | Exact Command / Action | Key Point to Say |
| :--- | :--- | :--- | :--- | :--- |
| **0:00 – 0:25** | **1. Warehouse & Rover** | Cyberwave **Tab 1**: 3D industrial warehouse + virtual Safety Inspection Rover (slowly orbit once). | *(Mouse only — orbit camera)* | "This is CyberGuard Rover in Cyberwave: a virtual industrial warehouse with our Safety Inspection Rover." |
| **0:25 – 0:50** | **2. Existing Workflow** | Cyberwave **Tab 2**: *Warehouse Rover Safety Inspection* workflow graph (`Manual Trigger` → `Twin Control`). | Click **Run** and show execution status succeed. | "Our existing workflow connects a Manual Trigger to Twin Control, giving us an operator-initiated baseline inside Cyberwave." |
| **0:50 – 1:25** | **3. Normal Patrol (4/4 Zones)** | Switch to **PowerShell**, then open the generated green route map in browser. | `python main.py --scenario normal --step-delay 0.04` then `start reports\inspection_normal_map.html` | "Our Python companion runs a local simulation across all four zones—Dock A, Rack Aisle B, Hazmat Bay C, and Charging Bay D—completing with zero alerts and a full SVG route map." |
| **1:25 – 2:00** | **4. Obstacle Detection & Latched E-Stop** | **PowerShell** showing `OBSTACLE_CAUTION` then `OBSTACLE_ESTOP`, then browser showing the red E-Stop map. | `python main.py --scenario obstacle_estop --step-delay 0.12` then `start reports\inspection_obstacle_estop_map.html` | "When a dropped pallet blocks the path, simulated distance sensing slows the rover at caution range and latches an emergency stop at 0.71 meters—requiring manual reset before resuming." |
| **2:00 – 2:28** | **5. Thermal Hazard Alert** | **PowerShell** showing `THERMAL_HAZARD` in `ZONE-C`, then browser showing the hazard map. | `python main.py --scenario hazard_alert --step-delay 0.03` then `start reports\inspection_hazard_alert_map.html` | "In the thermal hazard scenario, the rover flags a single deduplicated 44.5°C overheat alert in Cold & Hazmat Bay C and finishes the patrol marked `COMPLETED_WITH_ALERTS`." |
| **2:28 – 2:45** | **6. Reports & Architecture Wrap-Up** | Show `reports\inspection_obstacle_estop.md` (or VS Code file list) alongside Cyberwave **Tab 1**. | `Get-Content reports\inspection_obstacle_estop.md` | "Every run exports JSON, Markdown, and HTML maps—clearly labeled as simulated telemetry. When connected via the official Cyberwave Python SDK and API token, the same bridge can trigger workflows, sync twin positions, and raise alerts." |

---

## Pacing Notes (Why These Delays Work)

- `normal` is **59 steps** → `--step-delay 0.04` runs in ~2.4 seconds.
- `obstacle_estop` is **13 steps** → `--step-delay 0.12` runs in ~1.6 seconds (easy to read the E-Stop halt live).
- `hazard_alert` is **67 steps** → `--step-delay 0.03` runs in ~2.0 seconds.

Total target runtime: **~2 minutes 45 seconds** (15-second safety buffer under 3:00).

---

## Quick Post-Recording Check

- [ ] Video length is under **3:00**.
- [ ] All 6 required elements appear clearly (warehouse + rover, existing workflow, normal 4/4 patrol, caution + latched E-Stop, thermal hazard alert, HTML maps + Markdown/JSON reports).
- [ ] Terminal text and HTML maps are readable at 1080p.
- [ ] No API keys or unrelated folders are visible.
- [ ] Voiceover honestly labels Python sensor readings as local simulation.
