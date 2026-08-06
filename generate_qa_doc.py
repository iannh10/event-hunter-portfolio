#!/usr/bin/env python3
"""
Generates a Word (.docx) version of the QA documentation.
"""
from docx import Document
from docx.shared import Pt, RGBColor, Inches
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml.ns import qn
from docx.oxml import OxmlElement
import datetime

def set_cell_bg(cell, hex_color):
    """Set a table cell's background color."""
    tc = cell._tc
    tcPr = tc.get_or_add_tcPr()
    shd = OxmlElement('w:shd')
    shd.set(qn('w:val'), 'clear')
    shd.set(qn('w:color'), 'auto')
    shd.set(qn('w:fill'), hex_color)
    tcPr.append(shd)

doc = Document()

# ── Page Margins ────────────────────────────────────────
section = doc.sections[0]
section.top_margin    = Inches(1)
section.bottom_margin = Inches(1)
section.left_margin   = Inches(1.2)
section.right_margin  = Inches(1.2)

# ── Colour Palette ──────────────────────────────────────
NAVY    = RGBColor(0x1F, 0x38, 0x64)
TEAL    = RGBColor(0x00, 0x70, 0xC0)
GREEN   = RGBColor(0x37, 0x86, 0x30)
GRAY    = RGBColor(0x59, 0x59, 0x59)
WHITE   = RGBColor(0xFF, 0xFF, 0xFF)
LGTEAL  = "DEEAF1"   # header fill (hex string for table shading)
LGREEN  = "E2EFDA"
LAMBER  = "FFF2CC"

# ── Helpers ────────────────────────────────────────────
def heading1(text):
    p = doc.add_paragraph()
    run = p.add_run(text)
    run.bold = True
    run.font.size = Pt(18)
    run.font.color.rgb = NAVY
    p.space_after = Pt(4)
    return p

def heading2(text):
    p = doc.add_paragraph()
    run = p.add_run(text)
    run.bold = True
    run.font.size = Pt(13)
    run.font.color.rgb = TEAL
    p.space_before = Pt(12)
    p.space_after  = Pt(2)
    return p

def heading3(text):
    p = doc.add_paragraph()
    run = p.add_run(text)
    run.bold = True
    run.font.size = Pt(11)
    run.font.color.rgb = NAVY
    p.space_before = Pt(8)
    p.space_after  = Pt(2)
    return p

def body(text, bold=False, italic=False, color=None):
    p = doc.add_paragraph()
    run = p.add_run(text)
    run.bold   = bold
    run.italic = italic
    run.font.size = Pt(10)
    if color:
        run.font.color.rgb = color
    p.space_after = Pt(4)
    return p

def bullet(text, level=0):
    p = doc.add_paragraph(style='List Bullet')
    run = p.add_run(text)
    run.font.size = Pt(10)
    p.paragraph_format.left_indent = Inches(0.25 * (level + 1))
    p.space_after = Pt(2)
    return p

def code_block(text):
    """Mono-spaced shaded paragraph for terminal commands."""
    p = doc.add_paragraph()
    run = p.add_run(text)
    run.font.name = 'Courier New'
    run.font.size = Pt(9)
    run.font.color.rgb = RGBColor(0xC7, 0x25, 0x4E)
    # Light gray shading via paragraph style tweak
    p.paragraph_format.left_indent  = Inches(0.3)
    p.paragraph_format.right_indent = Inches(0.3)
    p.space_before = Pt(2)
    p.space_after  = Pt(2)
    return p

def divider():
    doc.add_paragraph("─" * 72)

# ══════════════════════════════════════════════════════
#   TITLE BLOCK
# ══════════════════════════════════════════════════════
p_title = doc.add_paragraph()
p_title.alignment = WD_ALIGN_PARAGRAPH.CENTER
r = p_title.add_run("Conference Scraper & Lead Gen Agent")
r.bold = True
r.font.size = Pt(22)
r.font.color.rgb = NAVY

p_sub = doc.add_paragraph()
p_sub.alignment = WD_ALIGN_PARAGRAPH.CENTER
r2 = p_sub.add_run("QA Testing Documentation")
r2.bold = True
r2.font.size  = Pt(14)
r2.font.color.rgb = TEAL

p_meta = doc.add_paragraph()
p_meta.alignment = WD_ALIGN_PARAGRAPH.CENTER
r3 = p_meta.add_run(f"Generated: {datetime.datetime.now().strftime('%B %d, %Y')}   |   Prepared by: Ian Huang   |   Reviewer: Riya")
r3.font.size  = Pt(9)
r3.font.color.rgb = GRAY
r3.italic = True

divider()

# ══════════════════════════════════════════════════════
#   OVERVIEW
# ══════════════════════════════════════════════════════
heading1("Overview")
body(
    "This document provides the full Quality Assurance testing plan for the Insika Conference Scraper "
    "and Lead Generation Agent. The system has been architected not just as a standalone Python scraper, "
    "but as a fully scalable Agentic Skill Backend — designed to plug directly into AI Agent workflows "
    "(modeled after existing Autodesk agent skills for HR, Sales, and Legal) as an automated Event "
    "Intelligence and Lead Generation tool."
)

# ══════════════════════════════════════════════════════
#   PREREQUISITES
# ══════════════════════════════════════════════════════
heading1("Prerequisites")
body("Before running any QA tests, ensure your local environment is fully configured:", bold=True)

heading3("1. Python 3.10+")
body("Verify your Python version:")
code_block("python3 --version")

heading3("2. Install Python Dependencies")
code_block("pip3 install -r requirements.txt")

heading3("3. Install Playwright Browser Binaries")
body("This project uses Playwright to render JavaScript-heavy conference sites (e.g., Money20/20). "
     "You must install the Chromium binary:")
code_block("playwright install chromium")

divider()

# ══════════════════════════════════════════════════════
#   TEST CASE 1
# ══════════════════════════════════════════════════════
heading1("Test Case 1: Core Scraper & Aggregator Engine")
body("Objective: Verify that the main orchestrator successfully runs aggregators (automated event discovery) "
     "and speaker scrapers without timing out or crashing.", italic=True, color=GRAY)

heading3("Steps")
bullet("Open your terminal in the project root directory.")
bullet("Run the main orchestrator:")
code_block("python3 run.py")

heading3("Expected Results")

# Results table
tbl1 = doc.add_table(rows=1, cols=2)
tbl1.style = 'Table Grid'
hdr = tbl1.rows[0].cells
hdr[0].text = "Component"
hdr[1].text = "Expected Log Output"
for cell in hdr:
    set_cell_bg(cell, LGTEAL)
    cell.paragraphs[0].runs[0].bold = True
    cell.paragraphs[0].runs[0].font.size = Pt(10)

rows_data = [
    ("Aggregator Engine",    "[INFO] Discovered and logged 5 events."),
    ("Scraper - Money20/20", "[INFO] [money2020_usa_2026] page changed, parsing speakers"),
    ("Scraper - Groceryshop","[INFO] [groceryshop_2026] page changed, parsing speakers"),
    ("Scraper - Unbound",    "[INFO] [unbound_2026] page changed but 0 speakers parsed (placeholder)"),
    ("Skipped (no URL)",     "[INFO] [b2b_expo_fall_2026] no speaker_source_url set yet, skipping scrape"),
    ("Final Summary",        "[INFO] Run complete. Checked: 11, Errors: 0"),
]
for label, expected in rows_data:
    row_cells = tbl1.add_row().cells
    row_cells[0].text = label
    row_cells[1].paragraphs[0].add_run(expected).font.name = 'Courier New'
    row_cells[1].paragraphs[0].runs[0].font.size = Pt(9)

doc.add_paragraph()

heading3("Pass Criteria")
bullet("Script runs to completion without uncaught exceptions.")
bullet("Zero [ERROR] lines in the terminal output.")
bullet("All JS-heavy sites (Money20/20, Groceryshop) are reached without Playwright timeouts.")
bullet("The directory aggregator logs its checked sources, accepted candidates, and rejection reasons.")

divider()

# ══════════════════════════════════════════════════════
#   TEST CASE 2
# ══════════════════════════════════════════════════════
heading1("Test Case 2: Data Integrity & Excel Export")
body("Objective: Verify that the database correctly tracks state, and that the exported Excel file is "
     "properly formatted with correct data and chronological sorting.", italic=True, color=GRAY)

heading3("Steps")
bullet("After running run.py (which auto-exports), OR trigger manually:")
code_block("python3 export_xlsx.py")
bullet("Open the generated file: Insika_Conference_Tracker_Export.xlsx")

heading3("Expected Results — Events Calendar Tab")
bullet("Events are sorted chronologically (closest date at top, furthest at bottom).")
bullet("Rows with unparseable dates are excluded from the Events Calendar tab.")
bullet("Academic, non-U.S., past, and incomplete directory candidates are rejected before insertion.")
bullet("Color coding is correct: Green = Confirmed, Amber = Partial, Red = Unconfirmed.")

heading3("Expected Results — Speaker Leads Tab")
bullet("Fully populated with speakers from Groceryshop 2026 and Money20/20 USA 2026.")
bullet("Each row includes: Name, Title, Company, Event, Session Topic, and Profile URL.")

heading3("Expected Results — Change Log Tab")
bullet("All speaker additions and event discoveries are timestamped and logged.")
bullet("Entries are sorted most-recent-first.")

divider()

# ══════════════════════════════════════════════════════
#   TEST CASE 3
# ══════════════════════════════════════════════════════
heading1("Test Case 3: Cloud Skill Agent (Agentic Workflow)")
body("Objective: Verify that the AI Agent Skill aligns with the team's established Autodesk agent skill "
     "standard (HR, Sales, Legal agents). This is the core deliverable for the agentic platform integration.", 
     italic=True, color=GRAY)

heading3("Steps")
bullet("Open the hidden .agents directory in your code editor (it is included in the project root).")
bullet("Navigate to and open: .agents/skills/autodesk-event-hunt/SKILL.md")
bullet("If you do not see it in your file explorer, press Command + Shift + . in Mac Finder to reveal hidden folders.")

heading3("Expected Results")
bullet("The SKILL.md file clearly defines which Autodesk verticals the agent covers (AEC, Manufacturing, M&E, Platform).")
bullet("Phase 1-4 of the Event Hunt Workflow are clearly documented.")
bullet("Phase 3b covers how the AI should build an Aggregator to auto-discover event directories.")
bullet("Phase 4 confirms that the exported Excel is automatically sorted chronologically.")
bullet("The Output Format section matches the reporting structure used in other Autodesk agent skills.")

divider()

# ══════════════════════════════════════════════════════
#   SIGN-OFF TABLE
# ══════════════════════════════════════════════════════
heading1("QA Sign-off")
body("Please complete this table and return to Ian before final delivery.", bold=True)

signoff = doc.add_table(rows=1, cols=4)
signoff.style = 'Table Grid'
hdr2 = signoff.rows[0].cells
for cell, txt in zip(hdr2, ["Test Case", "Reviewer", "Status", "Notes"]):
    cell.text = txt
    set_cell_bg(cell, LGTEAL)
    cell.paragraphs[0].runs[0].bold = True
    cell.paragraphs[0].runs[0].font.size = Pt(10)

for tc_name in [
    "TC1 — Core Scraper & Aggregator",
    "TC2 — Data Integrity & Excel Export",
    "TC3 — Cloud Skill Agent",
]:
    row_cells = signoff.add_row().cells
    row_cells[0].text = tc_name
    row_cells[1].text = "Riya"
    row_cells[2].text = "[ ] Pass  [ ] Fail"
    row_cells[3].text = ""

doc.add_paragraph()
body("Feedback & sign-off: Please log any Playwright timeout errors, Excel formatting issues, or SKILL.md "
     "alignment concerns and return to Ian for a final bug-fix pass before delivery.", 
     italic=True, color=GRAY)

# ══════════════════════════════════════════════════════
#   SAVE
# ══════════════════════════════════════════════════════
out = "QA_Documentation.docx"
doc.save(out)
print(f"Saved: {out}")
