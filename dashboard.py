"""Zero-dependency HTML/SVG warehouse map generator for demos & reports."""

from __future__ import annotations

import html
from pathlib import Path
from typing import List


def write_html_map(
    html_path: Path,
    scenario: str,
    status: str,
    width_m: float,
    height_m: float,
    path: List[dict],
    zones: List[dict],
    obstacles: List[dict],
    hazards: List[dict],
    alerts: List[dict],
    estop_triggered: bool,
) -> None:
    """Write a clean, self-contained HTML page with an SVG warehouse map."""
    scale = 52
    pad = 40
    svg_w = int(width_m * scale + pad * 2)
    svg_h = int(height_m * scale + pad * 2)

    def sx(x: float) -> float:
        return pad + x * scale

    def sy(y: float) -> float:
        return pad + (height_m - y) * scale

    # Grid lines
    grid_parts = []
    for gx in range(int(width_m) + 1):
        px = sx(gx)
        grid_parts.append(
            f'<line x1="{px:.1f}" y1="{pad}" x2="{px:.1f}" y2="{svg_h - pad}" stroke="#1e293b" stroke-width="1"/>'
        )
    for gy in range(int(height_m) + 1):
        py = sy(gy)
        grid_parts.append(
            f'<line x1="{pad}" y1="{py:.1f}" x2="{svg_w - pad}" y2="{py:.1f}" stroke="#1e293b" stroke-width="1"/>'
        )

    # Hazard circles
    hazard_parts = []
    for hz in hazards:
        color = "#ef4444" if hz["temperature_c"] >= 38.0 else "#f59e0b"
        hazard_parts.append(
            f'<circle cx="{sx(hz["x"]):.1f}" cy="{sy(hz["y"]):.1f}" r="{hz["radius"] * scale:.1f}" '
            f'fill="{color}" fill-opacity="0.16" stroke="{color}" stroke-dasharray="6,4" stroke-width="2"/>'
            f'<text x="{sx(hz["x"]):.1f}" y="{sy(hz["y"]) - hz["radius"] * scale - 6:.1f}" '
            f'fill="{color}" font-size="11" text-anchor="middle">{html.escape(hz["name"])} ({hz["temperature_c"]:.1f}C)</text>'
        )

    # Obstacles
    obs_parts = []
    for obs in obstacles:
        obs_parts.append(
            f'<circle cx="{sx(obs["x"]):.1f}" cy="{sy(obs["y"]):.1f}" r="{obs["radius"] * scale:.1f}" '
            f'fill="#475569" stroke="#f97316" stroke-width="2"/>'
            f'<text x="{sx(obs["x"]):.1f}" y="{sy(obs["y"]) + 4:.1f}" '
            f'fill="#f8fafc" font-size="10" text-anchor="middle">{html.escape(obs["name"])}</text>'
        )

    # Inspection zones
    zone_parts = []
    for z in zones:
        zone_parts.append(
            f'<rect x="{sx(z["x"]) - 12:.1f}" y="{sy(z["y"]) - 12:.1f}" width="24" height="24" rx="5" '
            f'fill="#0ea5e9" fill-opacity="0.22" stroke="#38bdf8" stroke-width="2"/>'
            f'<text x="{sx(z["x"]):.1f}" y="{sy(z["y"]) + 28:.1f}" '
            f'fill="#e2e8f0" font-size="11" text-anchor="middle">{html.escape(z["zone_id"])}</text>'
        )

    # Rover path polyline
    points = " ".join(f"{sx(p['x']):.1f},{sy(p['y']):.1f}" for p in path)
    path_color = "#ef4444" if estop_triggered else "#22c55e"
    start_pt = path[0]
    end_pt = path[-1]

    badge_color = "#dc2626" if estop_triggered else ("#d97706" if alerts else "#16a34a")
    alert_items = "".join(
        f"<li><strong>[{html.escape(a['severity'].upper())}] {html.escape(a['code'])}</strong> "
        f"({a['x']:.2f}, {a['y']:.2f}) — {html.escape(a['message'])}</li>"
        for a in alerts
    ) or "<li>No safety alerts triggered during this run.</li>"

    page = f"""<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="UTF-8" />
  <title>CyberGuard Rover — {html.escape(scenario)} Map</title>
  <style>
    body {{
      font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", sans-serif;
      background: #0b1120;
      color: #e2e8f0;
      margin: 0;
      padding: 24px;
    }}
    .wrap {{ max-width: 980px; margin: 0 auto; }}
    .header {{ display: flex; justify-content: space-between; align-items: center; margin-bottom: 16px; }}
    .badge {{
      background: {badge_color};
      color: white;
      padding: 6px 12px;
      border-radius: 999px;
      font-size: 13px;
      font-weight: 600;
    }}
    .card {{
      background: #0f172a;
      border: 1px solid #1e293b;
      border-radius: 12px;
      padding: 16px;
      margin-bottom: 16px;
    }}
    svg {{ width: 100%; height: auto; background: #020617; border-radius: 8px; }}
    ul {{ margin: 8px 0 0 18px; line-height: 1.6; }}
    .note {{ color: #94a3b8; font-size: 12px; margin-top: 8px; }}
  </style>
</head>
<body>
  <div class="wrap">
    <div class="header">
      <div>
        <h1 style="margin:0;">CyberGuard Rover — Warehouse Map</h1>
        <div class="note">Scenario: <strong>{html.escape(scenario)}</strong> | Source: local simulated telemetry</div>
      </div>
      <div class="badge">{html.escape(status)}</div>
    </div>

    <div class="card">
      <svg viewBox="0 0 {svg_w} {svg_h}" xmlns="http://www.w3.org/2000/svg">
        {''.join(grid_parts)}
        <rect x="{pad}" y="{pad}" width="{width_m * scale:.1f}" height="{height_m * scale:.1f}"
              fill="none" stroke="#334155" stroke-width="2"/>
        {''.join(hazard_parts)}
        {''.join(obs_parts)}
        {''.join(zone_parts)}
        <polyline points="{points}" fill="none" stroke="{path_color}" stroke-width="3" stroke-linecap="round" stroke-linejoin="round"/>
        <circle cx="{sx(start_pt['x']):.1f}" cy="{sy(start_pt['y']):.1f}" r="7" fill="#38bdf8" stroke="#020617" stroke-width="2"/>
        <circle cx="{sx(end_pt['x']):.1f}" cy="{sy(end_pt['y']):.1f}" r="8" fill="{path_color}" stroke="#ffffff" stroke-width="2"/>
        <text x="{sx(start_pt['x']):.1f}" y="{sy(start_pt['y']) - 12:.1f}" fill="#38bdf8" font-size="11" text-anchor="middle">START</text>
        <text x="{sx(end_pt['x']):.1f}" y="{sy(end_pt['y']) - 13:.1f}" fill="#f8fafc" font-size="11" text-anchor="middle">{'E-STOP' if estop_triggered else 'END'}</text>
      </svg>
    </div>

    <div class="card">
      <h3 style="margin-top:0;">Safety Alerts</h3>
      <ul>{alert_items}</ul>
    </div>
  </div>
</body>
</html>
"""
    html_path.write_text(page, encoding="utf-8")
