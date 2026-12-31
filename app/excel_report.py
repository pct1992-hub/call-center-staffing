"""Build the Excel download. Totals are live formulas. Author: Peter Thompson"""
import io

import pandas as pd
from openpyxl import Workbook
from openpyxl.formatting.rule import ColorScaleRule
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter as col

import planner as p

BOLD, HEAD = Font(bold=True), Font(bold=True, color="FFFFFF")
FILL = PatternFill("solid", fgColor="257DE0")
MONEY, WHOLE, SHARE = '"$"#,##0', "#,##0", "0%"


def header(ws, row, names):
    for i, n in enumerate(names, 1):
        c = ws.cell(row, i, n)
        c.font, c.fill, c.alignment = HEAD, FILL, Alignment(wrap_text=True, vertical="center")


def widths(ws, sizes):
    for i, w in enumerate(sizes, 1):
        ws.column_dimensions[col(i)].width = w


def build(a, plan, need, service, months, curve, scenario, link, status=""):
    wb = Workbook()
    wb.properties.creator = wb.properties.lastModifiedBy = "Peter Thompson"
    wb.properties.title = "Staffing and Budget Planner"

    ws = wb.active
    ws.title = "Assumptions"
    ws["A1"], ws["A1"].font = "Staffing and Budget Planner", Font(bold=True, size=14)
    ws["A2"] = "These results use the assumptions below. They are for a call center like NYC 311, not NYC 311 itself."
    if status:
        ws["A3"], ws["A3"].font = status, BOLD
    header(ws, 4, ["Assumption", "Value", "Where It Comes From"])
    rows = [("Change in Call Volume", a.volume_change, SHARE, "Your choice"), ("Calls Missing from the Public File", a.missing_calls, SHARE, "Your choice"),
            ("Share Moved to Digital Channels", a.digital_share, SHARE, "Your choice"), ("Average Call Length (Minutes)", a.call_minutes, "0.0", "Default is a published city average of about six minutes"),
            ("Service Target", a.target_share, SHARE, "The city's target is 80%"), ("Answered Within (Seconds)", a.target_seconds, "0", "The city's measure is 30 seconds"),
            ("Average Patience (Minutes)", a.patience_minutes, "0.0", "Example, not a city figure"), ("Time off the Phone", a.off_phone, SHARE, "Example, not a city figure"),
            ("Largest Part-Time Share", a.part_time_share, SHARE, "Your choice"), ("Hourly Pay", a.hourly_pay, '"$"0.00', "Default is the median salary in city payroll data divided by 1,820 hours"),
            ("Benefits as a Share of Pay", a.benefits, SHARE, "Example based on national figures for government office workers"),
            ("Overtime Pay (Times Hourly Pay)", a.overtime_rate, "0.00", "Example, not a city figure"), ("Scenario", scenario, "@", "Your choice")]
    for i, (n, v, f, why) in enumerate(rows, 5):
        ws.cell(i, 1, n); c = ws.cell(i, 2, v); c.number_format = f; ws.cell(i, 3, why)
    at = {r[0]: f"Assumptions!$B${i}" for i, r in enumerate(rows, 5)}
    if link:
        ws.cell(len(rows) + 6, 1, "Planner").font = BOLD
        ws.cell(len(rows) + 6, 2, link)
    widths(ws, [38, 14, 66])

    ws = wb.create_sheet("Budget")
    header(ws, 1, ["Month", "Regular Hours", "Overtime Hours", "Base Pay", "Benefits", "Overtime", "Total Cost", "Calls", "Cost per Call"])
    for i, m in enumerate(months["months"], 2):
        ws.cell(i, 1, m["month"]); ws.cell(i, 2, round(m["regular_hours"], 1)); ws.cell(i, 3, round(m["overtime_hours"], 1))
        ws.cell(i, 4, f"=B{i}*{at['Hourly Pay']}"); ws.cell(i, 5, f"=D{i}*{at['Benefits as a Share of Pay']}")
        ws.cell(i, 6, f"=C{i}*{at['Hourly Pay']}*{at['Overtime Pay (Times Hourly Pay)']}"); ws.cell(i, 7, f"=SUM(D{i}:F{i})")
        ws.cell(i, 8, round(m["calls"])); ws.cell(i, 9, f"=IF(H{i}=0,0,G{i}/H{i})")
    last = len(months["months"]) + 1
    ws.cell(last + 1, 1, "Total")
    for c in range(2, 9):
        ws.cell(last + 1, c, f"=SUM({col(c)}2:{col(c)}{last})")
    ws.cell(last + 1, 9, f"=IF(H{last + 1}=0,0,G{last + 1}/H{last + 1})")
    for r in range(2, last + 2):
        for c in range(2, 10):
            ws.cell(r, c).number_format = '"$"0.00' if c == 9 else MONEY if c in (4, 5, 6, 7) else WHOLE
    for c in range(1, 10):
        ws.cell(last + 1, c).font = BOLD
    ws.cell(last + 3, 1, "Full-Time Positions").font = BOLD
    ws.cell(last + 3, 2, months["positions"])
    ws.cell(last + 4, 1, "Each position is paid for 35 hours a week all year. Overtime covers the busier months.")
    widths(ws, [22] + [15] * 8)

    ws = wb.create_sheet("Schedule")
    header(ws, 1, ["Shift Start", "Hours on Site", "Paid Hours a Day", "First Workday", "Days Off", "People", "Paid Hours a Week"])
    r = 2
    for kind, hours, paid in (("full", 8, 7), ("part", 4, 4)):
        for s in range(48):
            for d in range(7):
                n = int(plan[kind][s][d])
                if n:
                    for c, v in enumerate([p.HALF_HOURS[s], hours, paid, p.DAYS[d], f"{p.DAYS[(d + 5) % 7]} and {p.DAYS[(d + 6) % 7]}", n, f"=C{r}*5*F{r}"], 1):
                        ws.cell(r, c, v)
                    r += 1
    ws.cell(r, 1, "Total").font = BOLD
    for c in ("F", "G"):
        ws[f"{c}{r}"] = f"=SUM({c}2:{c}{r - 1})"
        ws[f"{c}{r}"].font = BOLD
    widths(ws, [13, 15, 17, 15, 26, 10, 18])

    for name, grid, fmt in (("People Needed", need, "0"), ("People Scheduled", plan["on_site"], "0"), ("Expected Service", service["share"], "0%")):
        ws = wb.create_sheet(name)
        header(ws, 1, ["Half Hour"] + p.DAYS)
        for s in range(48):
            ws.cell(s + 2, 1, p.HALF_HOURS[s])
            for d in range(7):
                c = ws.cell(s + 2, d + 2, float(grid[d][s])); c.number_format = fmt
        if fmt == "0":
            ws.cell(50, 1, "Total Paid Hours").font = BOLD
            for d in range(7):
                ws.cell(50, d + 2, f"=SUM({col(d + 2)}2:{col(d + 2)}49)/2").number_format = WHOLE
            ws.conditional_formatting.add("B2:H49", ColorScaleRule(start_type="min", start_color="FFFFFF", end_type="max", end_color="6AABF1"))
        else:
            ws.conditional_formatting.add("B2:H49", ColorScaleRule(start_type="num", start_value=0.5, start_color="F3B3A8", end_type="num", end_value=0.9, end_color="FFFFFF"))
        ws.freeze_panes = "B2"
        widths(ws, [18] + [12] * 7)

    ws = wb.create_sheet("Cost of Better Service")
    header(ws, 1, ["Service Target", "Full-Time Positions", "Annual Cost", "Extra Cost over the Row Above"])
    for i, c in enumerate(curve, 2):
        ws.cell(i, 1, c["target"]).number_format = SHARE
        ws.cell(i, 2, c["positions"]).number_format = WHOLE
        ws.cell(i, 3, round(c["total"])).number_format = MONEY
        if i > 2:
            ws.cell(i, 4, f"=C{i}-C{i - 1}").number_format = MONEY
    widths(ws, [16, 20, 16, 30])
    for ws in wb:
        ws.sheet_view.showGridLines = False
    out = io.BytesIO()
    wb.save(out)
    return out.getvalue()
