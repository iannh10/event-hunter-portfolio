#!/usr/bin/env python3
"""
Generates the same Events Calendar / Speaker Leads workbook format as
the original manual research, but pulled live from the SQLite DB --
run this anytime after run.py to get a fresh xlsx snapshot.

Usage: python3 export_xlsx.py [output_path]
"""
import re
import sys
from datetime import datetime
from pathlib import Path
from openpyxl import Workbook
from openpyxl.styles import Font, PatternFill, Alignment, Border, Side
from openpyxl.utils import get_column_letter

import db

NAVY = "1F3864"
GREEN = "E2EFDA"
AMBER = "FFF2CC"
RED = "FCE4E4"
REGION_GRAY = "E7E6E6"
WHITE = "FFFFFF"

header_font = Font(name="Arial", bold=True, color=WHITE, size=11)
header_fill = PatternFill("solid", fgColor=NAVY)
title_font = Font(name="Arial", bold=True, size=14, color=NAVY)
subtitle_font = Font(name="Arial", italic=True, size=10, color="595959")
normal_font = Font(name="Arial", size=10)
bold_font = Font(name="Arial", bold=True, size=10)
thin = Side(style="thin", color="BFBFBF")
border = Border(left=thin, right=thin, top=thin, bottom=thin)


def status_fill(status):
    if status == "Confirmed lineup":
        return PatternFill("solid", fgColor=GREEN)
    if status == "Partial lineup":
        return PatternFill("solid", fgColor=AMBER)
    return PatternFill("solid", fgColor=RED)


def style_header_row(ws, row, ncols):
    for c in range(1, ncols + 1):
        cell = ws.cell(row=row, column=c)
        cell.font = header_font
        cell.fill = header_fill
        cell.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
        cell.border = border


def autosize(ws, widths):
    for i, w in enumerate(widths, 1):
        ws.column_dimensions[get_column_letter(i)].width = w


def parse_date(date_str):
    """Return the first concrete event date, or None when it is unparseable."""
    if not date_str:
        return None
    try:
        match = re.search(r'(Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)[a-z]*\s+(\d{1,2})?.*?(20\d\d)', date_str, re.IGNORECASE)
        if match:
            month = match.group(1)[:3].title()
            day = match.group(2) or '1'
            year = match.group(3)
            return datetime.strptime(f'{month} {day} {year}', '%b %d %Y')
            
        match2 = re.search(r'(Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)[a-z]*.*?(20\d\d)', date_str, re.IGNORECASE)
        if match2:
            month = match2.group(1)[:3].title()
            year = match2.group(2)
            return datetime.strptime(f'{month} 1 {year}', '%b %d %Y')
    except Exception:
        pass
    return None

def export(output_path: str):
    db.init_db()
    conn = db.get_conn()
    wb = Workbook()

    # ---- Events Calendar ----
    ws = wb.active
    ws.title = "Events Calendar"
    ws.merge_cells("A1:L1")
    ws["A1"] = "Event Hunter — U.S. Marketing Conference Calendar (regional live export from scraper DB)"
    ws["A1"].font = title_font
    ws.merge_cells("A2:L2")
    ws["A2"] = f"Generated {db.now_iso()}. Upcoming & active events only. Non-US rows are shaded gray; status reflects the last scraper run."
    ws["A2"].font = subtitle_font

    headers = ["Event", "Dates", "Location", "Region", "Focus area", "Est. attendees",
               "Speaker lineup status", "Data type", "Speaker source URL",
               "Directory source URL", "Event URL", "Last changed"]
    style_header_row(ws, 4, len(headers))
    for c, h in enumerate(headers, 1):
        ws.cell(row=4, column=c, value=h)

    # Fetch all events, filter out past events, then sort chronologically
    today = datetime.now().replace(hour=0, minute=0, second=0, microsecond=0)
    events_data = [dict(r) for r in conn.execute("SELECT * FROM events")]
    events_data = [
        e for e in events_data
        if parse_date(e["dates"]) is not None and parse_date(e["dates"]) >= today
    ]
    events_data.sort(key=lambda x: parse_date(x["dates"]))

    r = 5
    for row in events_data:
        vals = [row["name"], row["dates"], row["location"], row["region"], row["focus_area"],
                row["est_attendees"], row["lineup_status"], row["directory_type"],
                row["speaker_source_url"], row["directory_source_url"], row["event_url"],
                row["last_changed_at"]]
        for c, v in enumerate(vals, 1):
            cell = ws.cell(row=r, column=c, value=v)
            cell.font = normal_font
            cell.border = border
            cell.alignment = Alignment(vertical="top", wrap_text=True)
        ws.cell(row=r, column=7).fill = status_fill(row["lineup_status"])
        ws.cell(row=r, column=7).font = bold_font
        ws.cell(row=r, column=8).font = bold_font
        if (row["region"] or "US") != "US":
            ws.cell(row=r, column=4).fill = PatternFill("solid", fgColor=REGION_GRAY)
            ws.cell(row=r, column=4).font = bold_font
        ws.row_dimensions[r].height = 45
        r += 1

    ws.freeze_panes = "A5"
    autosize(ws, [26, 20, 16, 10, 24, 14, 16, 14, 30, 36, 30, 22])
    ws.auto_filter.ref = f"A4:L{max(r - 1, 4)}"

    # ---- Speaker Leads ----
    ws2 = wb.create_sheet("Speaker Leads")
    ws2.merge_cells("A1:I1")
    ws2["A1"] = "Event Hunter — Speaker Leads (live export -- active speakers only)"
    ws2["A1"].font = title_font
    ws2.merge_cells("A2:I2")
    ws2["A2"] = "Publicly available info only. Feed into Apollo/Instantly/HubSpot for contact enrichment."
    ws2["A2"].font = subtitle_font

    headers2 = ["Speaker name", "Title", "Company", "Event", "Region", "Session topic",
                "Profile/bio link", "First seen", "Last seen"]
    style_header_row(ws2, 4, len(headers2))
    for c, h in enumerate(headers2, 1):
        ws2.cell(row=4, column=c, value=h)

    r2 = 5
    query = """
        SELECT s.*, e.name as event_name, e.region as region FROM speakers s
        JOIN events e ON s.event_id = e.event_id
        WHERE s.is_active = 1
        ORDER BY e.name, s.name
    """
    for row in conn.execute(query):
        vals = [row["name"], row["title"], row["company"], row["event_name"], row["region"],
                row["session_topic"], row["profile_url"], row["first_seen_at"], row["last_seen_at"]]
        for c, v in enumerate(vals, 1):
            cell = ws2.cell(row=r2, column=c, value=v)
            cell.font = normal_font
            cell.border = border
            cell.alignment = Alignment(vertical="top", wrap_text=True)
        ws2.row_dimensions[r2].height = 35
        r2 += 1

    ws2.freeze_panes = "A5"
    autosize(ws2, [20, 24, 22, 26, 10, 34, 26, 20, 20])
    ws2.auto_filter.ref = f"A4:I{max(r2 - 1, 4)}"

    # ---- Exhibitor Leads ----
    ws_ex = wb.create_sheet("Exhibitor Leads")
    ws_ex.merge_cells("A1:I1")
    ws_ex["A1"] = "Event Hunter — Exhibitor Leads (active public directory records)"
    ws_ex["A1"].font = title_font
    ws_ex.merge_cells("A2:I2")
    ws_ex["A2"] = "Company-level directory records. Booth and profile fields depend on what the public event directory exposes."
    ws_ex["A2"].font = subtitle_font

    headers_ex = ["Company", "Category", "Booth", "Event", "Region", "Profile link",
                  "Website", "First seen", "Last seen"]
    style_header_row(ws_ex, 4, len(headers_ex))
    for c, h in enumerate(headers_ex, 1):
        ws_ex.cell(row=4, column=c, value=h)

    r_ex = 5
    query_ex = """
        SELECT x.*, e.name as event_name, e.region as region
        FROM exhibitors x
        JOIN events e ON x.event_id = e.event_id
        WHERE x.is_active = 1
        ORDER BY e.name, x.name
    """
    for row in conn.execute(query_ex):
        vals = [row["name"], row["category"], row["booth"], row["event_name"], row["region"],
                row["profile_url"], row["website_url"], row["first_seen_at"], row["last_seen_at"]]
        for c, v in enumerate(vals, 1):
            cell = ws_ex.cell(row=r_ex, column=c, value=v)
            cell.font = normal_font
            cell.border = border
            cell.alignment = Alignment(vertical="top", wrap_text=True)
        ws_ex.row_dimensions[r_ex].height = 35
        r_ex += 1

    ws_ex.freeze_panes = "A5"
    autosize(ws_ex, [30, 24, 12, 34, 10, 42, 28, 20, 20])
    ws_ex.auto_filter.ref = f"A4:I{max(r_ex - 1, 4)}"

    # ---- Change Log ----
    ws3 = wb.create_sheet("Change Log")
    ws3.merge_cells("A1:D1")
    ws3["A1"] = "Event Hunter — Change Log (most recent first)"
    ws3["A1"].font = title_font
    ws3.merge_cells("A2:D2")
    ws3["A2"] = "Append-only audit trail. Most recent 500 entries. Types include speaker changes, fetch errors, event changes, and event_removed_cleanup."
    ws3["A2"].font = subtitle_font

    headers3 = ["Occurred at", "Event", "Change type", "Detail"]
    style_header_row(ws3, 3, len(headers3))
    for c, h in enumerate(headers3, 1):
        ws3.cell(row=3, column=c, value=h)

    r3 = 4
    query3 = """
        SELECT cl.*, e.name as event_name FROM change_log cl
        LEFT JOIN events e ON cl.event_id = e.event_id
        ORDER BY cl.log_id DESC LIMIT 500
    """
    for row in conn.execute(query3):
        vals = [row["occurred_at"], row["event_name"] or row["event_id"],
                row["change_type"], row["detail"]]
        for c, v in enumerate(vals, 1):
            cell = ws3.cell(row=r3, column=c, value=v)
            cell.font = normal_font
            cell.border = border
            cell.alignment = Alignment(vertical="top", wrap_text=True)
        r3 += 1

    ws3.freeze_panes = "A4"
    autosize(ws3, [22, 26, 20, 60])

    conn.close()
    wb.save(output_path)
    print(f"Exported to {output_path}")


if __name__ == "__main__":
    out = sys.argv[1] if len(sys.argv) > 1 else "Event Hunter.xlsx"
    export(out)
