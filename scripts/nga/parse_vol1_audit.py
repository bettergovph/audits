"""Parse CY 2025 Volume I Annex A, Audit Opinions (Part VI), Findings (Part VII), and Prior-Year Recs (Part VIII)."""

from __future__ import annotations

import re
import sqlite3
from pathlib import Path

from .common import (
    EntityRegistry,
    Word,
    group_words_to_rows,
    join_words,
    parse_amount,
    parse_int_token,
    pdftotext_bbox_pages,
)

OPINIONS_RANGE = (262, 343)
FINDINGS_RANGE = (352, 482)
RECS_RANGE = (484, 523)
ANNEX_A_RANGE = (559, 574)

NUM_RE = re.compile(r"^[\d,]+(?:\.\d+)?$|^\([\d,]+(?:\.\d+)?\)$")
INT_OR_DASH_RE = re.compile(r"^[\d,]+$|^-$")
OPINION_WORDS = {"Unmodified", "Unqualified", "Qualified", "Adverse", "Disclaimer"}


def _normalize_opinion(op: str | None) -> str:
    if not op:
        return "Unmodified"
    if op == "Unqualified":
        return "Unmodified"
    return op


def _parse_peso_from_text(text: str) -> float | None:
    """Extract primary peso amount mentioned in prose (e.g. '₱69.24 billion', 'PhP 107.50 million', 'P422.03 million')."""
    m = re.search(r"(?:₱|PhP|Php|P)\s*(\d[\d,]*(?:\.\d+)?)\s*(trillion|billion|million|thousand)?", text, re.I)
    if not m:
        return None
    val = float(m.group(1).replace(",", ""))
    unit = (m.group(2) or "").lower()
    if unit == "trillion":
        val *= 1e12
    elif unit == "billion":
        val *= 1e9
    elif unit == "million":
        val *= 1e6
    elif unit == "thousand":
        val *= 1e3
    return val


def parse_annex_a(
    pdf_path: Path,
    conn: sqlite3.Connection,
    registry: EntityRegistry,
    page_range: tuple[int, int] | None = ANNEX_A_RANGE,
) -> int:
    """Parse Part X Annex A (NGA directory + office addresses) to enrich nga_agencies."""
    if not page_range:
        return 0
    pages = pdftotext_bbox_pages(pdf_path, *page_range)
    cur_dept_id = None
    agencies_seen = 0
    cur_num = None
    cur_name_parts: list[str] = []
    cur_addr_parts: list[str] = []

    def _flush() -> None:
        nonlocal agencies_seen, cur_num, cur_name_parts, cur_addr_parts
        if cur_num is None or cur_dept_id is None:
            cur_num, cur_name_parts, cur_addr_parts = None, [], []
            return
        name = re.sub(r"\s+", " ", " ".join(cur_name_parts)).strip()
        addr = re.sub(r"\s+", " ", " ".join(cur_addr_parts)).strip() or None
        if name:
            registry.get_or_create_agency(
                cur_dept_id, name, office_address=addr, source="annex_a"
            )
            agencies_seen += 1
        cur_num, cur_name_parts, cur_addr_parts = None, [], []

    in_table = False
    for offset, (_, _, words) in enumerate(pages):
        rows = group_words_to_rows(words, y_tol=3.0)
        for r in rows:
            txt = join_words(r)
            if not txt or re.match(r"^\d{1,3}$", txt) and r[0].y1 > 750:
                continue
            if "National Government Agency" in txt and "Office Address" in txt:
                in_table = True
                continue
            if not in_table:
                continue

            num_w = [w for w in r if w.x1 < 100.0 and re.match(r"^\d{1,3}$", w.text)]
            left_w = [w for w in r if 100.0 <= w.x1 < 292.0]
            addr_w = [w for w in r if w.x1 >= 292.0]

            # Department header: starts at x1 < 98, no item number, no address
            if not num_w and not addr_w and r[0].x1 < 98.0:
                _flush()
                dept_txt = join_words(r)
                if dept_txt and "PART " not in dept_txt:
                    cur_dept_id = registry.get_or_create_department(dept_txt)
                continue

            if num_w:
                _flush()
                cur_num = int(num_w[0].text)
                if left_w:
                    cur_name_parts.append(join_words(left_w))
                if addr_w:
                    cur_addr_parts.append(join_words(addr_w))
            else:
                if left_w:
                    cur_name_parts.append(join_words(left_w))
                if addr_w:
                    cur_addr_parts.append(join_words(addr_w))

    _flush()
    conn.commit()
    return agencies_seen


def parse_part6_opinions(
    pdf_path: Path,
    fiscal_year: int,
    conn: sqlite3.Connection,
    registry: EntityRegistry,
    page_range: tuple[int, int] | None = OPINIONS_RANGE,
) -> dict:
    """Parse Part VI Summary of Audit Opinions (NCR Clusters, Regional SUCs, Regional SAAs)."""
    if not page_range:
        return {"rows_inserted": 0, "skipped": True, "breakdown": []}
    pages = pdftotext_bbox_pages(pdf_path, *page_range)
    inserted = 0

    scope = "ncr_cluster"
    cluster_or_region = "Cluster 1"
    cur_record: dict | None = None

    def _flush_opinion() -> None:
        nonlocal cur_record, inserted
        if not cur_record or not cur_record["agency_parts"]:
            cur_record = None
            return
        raw_name = re.sub(r"\s+", " ", " ".join(cur_record["agency_parts"])).strip()
        # Extract trailing parenthesized acronym if present
        m_acr = re.search(r"\(([A-Za-z0-9\-/&, ]{2,20})\)\s*$", raw_name)
        acr = m_acr.group(1).strip() if m_acr else None

        raw_reasons = "\n".join(cur_record["reason_lines"]).strip()
        # Clean bullet markers ('x ' or '- ') into structured bullets
        reasons_count = 0
        if raw_reasons:
            bullets = re.split(r"(?m)^(?:x|-|•)\s+", raw_reasons)
            cleaned_bullets = [re.sub(r"\s+", " ", b).strip() for b in bullets if b.strip()]
            reasons_count = len(cleaned_bullets) if cleaned_bullets else 1
            reasons_text = "\n".join(f"- {b}" for b in cleaned_bullets)
        else:
            reasons_text = None

        aid = registry.resolve_agency(raw_name)
        if aid and acr:
            registry.register_alias(aid, acr, "part6_acronym")
            registry.register_alias(aid, raw_name, "part6")

        opinion = _normalize_opinion(cur_record["opinion"])
        conn.execute(
            """INSERT INTO nga_audit_opinions
               (fiscal_year, scope, cluster_or_region, raw_agency_name, acronym, agency_id,
                opinion, reasons_text, reasons_count, source_page)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            (
                fiscal_year,
                cur_record["scope"],
                cur_record["cluster_or_region"],
                raw_name,
                acr,
                aid,
                opinion,
                reasons_text,
                reasons_count,
                cur_record["page"],
            ),
        )
        inserted += 1
        cur_record = None

    # Track column x-bands (updated from page headers whenever present)
    um_x = (195.0, 228.0)
    q_x = (228.0, 258.0)
    a_x = (258.0, 286.0)
    d_x = (286.0, 315.0)
    reason_min_x = 315.0

    for offset, (_, _, words) in enumerate(pages):
        pdf_page = page_range[0] + offset
        rows = group_words_to_rows(words, y_tol=3.0)
        if not rows:
            continue

        page_text = " ".join(join_words(r) for r in rows[:6])
        if "State Universities and Colleges" in page_text and "AUDIT" in " ".join(join_words(r) for r in rows[:10]):
            _flush_opinion()
            scope = "regional_suc"
        elif "Stand Alone Agencies" in page_text or "Stand-Alone Agencies" in page_text:
            _flush_opinion()
            scope = "regional_saa"

        # Detect header column positions on this page
        for r in rows[:12]:
            rt = join_words(r)
            if "UM" in rt and "Q" in rt and "A" in rt and "D" in rt:
                wmap = {w.text: (w.x1 + w.x2) / 2.0 for w in r}
                if {"UM", "Q", "A", "D"}.issubset(wmap):
                    cx_um, cx_q, cx_a, cx_d = wmap["UM"], wmap["Q"], wmap["A"], wmap["D"]
                    um_x = (cx_um - 18.0, (cx_um + cx_q) / 2.0)
                    q_x = ((cx_um + cx_q) / 2.0, (cx_q + cx_a) / 2.0)
                    a_x = ((cx_q + cx_a) / 2.0, (cx_a + cx_d) / 2.0)
                    d_x = ((cx_a + cx_d) / 2.0, cx_d + 18.0)
                    reason_min_x = cx_d + 18.0
                    break

        for r in rows:
            txt = join_words(r)
            if not txt:
                continue
            if re.match(r"^\d{1,3}$", txt) and r[0].y1 > 750:
                continue
            # Skip page header rows, cluster totals, and footnotes
            if (
                "SUMMARY OF AUDIT OPINIONS" in txt
                or "AUDIT OPINION" in txt
                or "REASON FOR MODIFIED" in txt
                or "Reasons for Opinion" in txt
                or "UM Q A D" in txt
                or txt.startswith("The audit opinions issued")
                or txt.startswith("for the issued modified")
                or "State Universities and Colleges (SUCs) for National" in txt
                or "Stand Alone Agencies (SAAs) for National" in txt
                or txt == "State Universities AUDIT"
                or txt == "and Colleges OPINION"
                or txt == "National"
                or txt.startswith("Government - AUDIT")
                or txt.startswith("Stand Alone OPINION")
                or txt == "Agency"
                or txt == "AGENCY"
            ):
                continue
            if re.match(r"^(TOTAL|GRAND TOTAL|Percentage to Total|Legend:|Note:|\*)", txt, re.I):
                _flush_opinion()
                continue
            if r[0].x1 < 92.0 and (txt.startswith("*") or "incomplete submission" in txt.lower() or "non-submission" in txt.lower()):
                _flush_opinion()
                continue

            # Cluster or Region heading
            if re.match(r"^Cluster\s+\d+", txt, re.I) and r[0].x1 < 120.0:
                _flush_opinion()
                cluster_or_region = txt
                continue
            if (
                re.match(
                    r"^(CORDILLERA|CAR|REGION\s+[IVX]+|NEGROS ISLAND REGION|NIR|BANGSAMORO|BARMM)",
                    txt,
                )
                and r[0].x1 < 120.0
                and not re.match(r"^\d+\.", txt)
            ):
                _flush_opinion()
                cluster_or_region = txt
                continue

            if scope == "ncr_cluster":
                num_w = [w for w in r if w.x1 < 92.0 and re.match(r"^\d{1,3}\.$", w.text)]
                ag_w = [w for w in r if 90.0 <= w.x1 < um_x[0]]
                mark_w = [w for w in r if um_x[0] <= w.x1 < reason_min_x]
                reas_w = [w for w in r if w.x1 >= reason_min_x]

                if num_w:
                    _flush_opinion()
                    op = None
                    for mw in mark_w:
                        cx = (mw.x1 + mw.x2) / 2.0
                        if um_x[0] <= cx < um_x[1]:
                            op = "Unmodified"
                        elif q_x[0] <= cx < q_x[1]:
                            op = "Qualified"
                        elif a_x[0] <= cx < a_x[1]:
                            op = "Adverse"
                        elif d_x[0] <= cx < d_x[1]:
                            op = "Disclaimer"
                    cur_record = {
                        "scope": scope,
                        "cluster_or_region": cluster_or_region,
                        "agency_parts": [join_words(ag_w)] if ag_w else [],
                        "opinion": op,
                        "reason_lines": [join_words(reas_w)] if reas_w else [],
                        "page": pdf_page,
                    }
                elif cur_record is not None:
                    if ag_w:
                        cur_record["agency_parts"].append(join_words(ag_w))
                    if mark_w and cur_record["opinion"] is None:
                        for mw in mark_w:
                            cx = (mw.x1 + mw.x2) / 2.0
                            if um_x[0] <= cx < um_x[1]:
                                cur_record["opinion"] = "Unmodified"
                            elif q_x[0] <= cx < q_x[1]:
                                cur_record["opinion"] = "Qualified"
                            elif a_x[0] <= cx < a_x[1]:
                                cur_record["opinion"] = "Adverse"
                            elif d_x[0] <= cx < d_x[1]:
                                cur_record["opinion"] = "Disclaimer"
                    if reas_w:
                        cur_record["reason_lines"].append(join_words(reas_w))
            else:
                # Regional SUCs and Regional SAAs: literal opinion words at x ~ 195..258
                num_w = [w for w in r if w.x1 < 92.0 and re.match(r"^\d{1,3}\.$", w.text)]
                ag_w = [w for w in r if 90.0 <= w.x1 < 192.0]
                op_w = [w for w in r if 190.0 <= w.x1 < 258.0 and w.text in OPINION_WORDS]
                reas_w = [w for w in r if w.x1 >= 258.0]

                if num_w:
                    _flush_opinion()
                    cur_record = {
                        "scope": scope,
                        "cluster_or_region": cluster_or_region,
                        "agency_parts": [join_words(ag_w)] if ag_w else [],
                        "opinion": op_w[0].text if op_w else None,
                        "reason_lines": [join_words(reas_w)] if reas_w else [],
                        "page": pdf_page,
                    }
                elif cur_record is not None:
                    if ag_w:
                        cur_record["agency_parts"].append(join_words(ag_w))
                    if op_w and cur_record["opinion"] is None:
                        cur_record["opinion"] = op_w[0].text
                    if reas_w:
                        cur_record["reason_lines"].append(join_words(reas_w))

    _flush_opinion()
    conn.commit()

    summary = conn.execute(
        """SELECT scope, opinion, COUNT(*),
                  SUM(CASE WHEN opinion != 'Unmodified' AND (reasons_text IS NULL OR reasons_text = '') THEN 1 ELSE 0 END)
           FROM nga_audit_opinions WHERE fiscal_year = ?
           GROUP BY scope, opinion""",
        (fiscal_year,),
    ).fetchall()
    return {
        "rows_inserted": inserted,
        "breakdown": [
            {"scope": s, "opinion": o, "count": c, "missing_reasons": m}
            for s, o, c, m in summary
        ],
    }


def parse_part7_findings(
    pdf_path: Path,
    fiscal_year: int,
    conn: sqlite3.Connection,
    registry: EntityRegistry,
    page_range: tuple[int, int] | None = FINDINGS_RANGE,
) -> dict:
    """Parse Part VII Significant & Common Audit Observations across NCR, Common Financial, SUCs, and SAAs."""
    if not page_range:
        return {"rows_inserted": 0, "skipped": True, "by_scope": []}
    start_pg = page_range[0]
    pages = pdftotext_bbox_pages(pdf_path, *page_range)
    inserted = 0

    mode = "ncr_obs"
    saa_start_pg = start_pg + 9999
    cur_cat_no = ""
    cur_cat_title = ""
    cur_rec: dict | None = None

    # Dynamic column layout for NCR observation tables
    col_layout: dict[str, tuple[float, float]] | None = None
    in_rec_table = False

    def _flush_finding() -> None:
        nonlocal cur_rec, inserted
        if not cur_rec:
            return
        obs = re.sub(r"\s+", " ", " ".join(cur_rec["obs_parts"])).strip()
        proj = re.sub(r"\s+", " ", " ".join(cur_rec["proj_parts"])).strip() or None
        ag = re.sub(r"\s+", " ", " ".join(cur_rec["agency_parts"])).strip() or None
        rec = re.sub(r"\s+", " ", " ".join(cur_rec.get("rec_parts", []))).strip() or None

        if not obs and not ag:
            cur_rec = None
            return
        if ag and ag.lower() in ("total", "grand total", "sub-total"):
            cur_rec = None
            return

        aid = registry.resolve_agency(ag) if ag else None
        conn.execute(
            """INSERT INTO nga_audit_findings
               (fiscal_year, scope, category_no, category_title, raw_agency_name, agency_id,
                project_or_fund, observation, recommendation, agency_count, amount_php,
                secondary_amount_php, reported_amount_raw, source_page)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            (
                fiscal_year,
                cur_rec["scope"],
                cur_rec["cat_no"],
                cur_rec["cat_title"],
                ag,
                aid,
                proj,
                obs or (proj or ""),
                rec,
                cur_rec.get("agency_count"),
                cur_rec.get("amount_php"),
                cur_rec.get("secondary_amount_php"),
                cur_rec.get("raw_amt"),
                cur_rec["page"],
            ),
        )
        inserted += 1
        cur_rec = None

    def _find_gutter(body_slice: list[list[Word]], x_lo: float, x_hi: float, default_x: float) -> float:
        """Find the widest empty horizontal gutter between x_lo and x_hi across body words."""
        if x_hi <= x_lo + 4:
            return default_x
        intervals = []
        for r in body_slice:
            for w in r:
                if w.x2 > x_lo and w.x1 < x_hi:
                    intervals.append((max(x_lo, w.x1), min(x_hi, w.x2)))
        if not intervals:
            return default_x
        intervals.sort()
        merged = [intervals[0]]
        for a, b in intervals[1:]:
            if a <= merged[-1][1]:
                merged[-1] = (merged[-1][0], max(merged[-1][1], b))
            else:
                merged.append((a, b))
        best_gap = 0.0
        best_mid = default_x
        for k in range(len(merged) - 1):
            gap = merged[k + 1][0] - merged[k][1]
            if gap > best_gap:
                best_gap = gap
                best_mid = (merged[k][1] + merged[k + 1][0]) / 2.0
        return best_mid if best_gap >= 6.0 else default_x

    def _detect_ncr_table_header(rows: list[list[Word]], idx: int) -> dict[str, tuple[float, float]] | None:
        """Detect column x-boundaries from an Observation table header row."""
        r = rows[idx]
        txt = join_words(r)
        if "Agency" in txt and "Recommendation" in txt and "Observation" not in txt:
            return {"_rec_table": (0.0, 999.0)}
        if "Observation" not in txt:
            return None
        # Also peek 1 line above/below for split multi-line headers like 'Amount / (Million P)'
        header_words = list(r)
        if idx > 0:
            header_words.extend(rows[idx - 1])
        if idx + 1 < len(rows):
            header_words.extend(rows[idx + 1])

        w_no = next((w for w in r if w.text == "No."), None)
        w_ag = next((w for w in r if w.text == "Agency"), None)
        w_obs = next((w for w in r if w.text == "Observation"), None)
        if not w_obs:
            return None

        # Special table 16: Observation | No. of NGAs | Amount (no Agency column)
        if not w_ag and "NGAs" in join_words(header_words):
            return {
                "no": (65.0, 125.0),
                "obs": (125.0, 415.0),
                "count": (415.0, 470.0),
                "amt1": (470.0, 560.0),
            }

        if not w_no or not w_ag:
            return None

        # Find optional middle column (Project / Program/Project / Funds / Nature) and Amount column(s)
        w_proj = next(
            (w for w in header_words if w.text in ("Project", "Funds", "Nature", "Program/") and w.x1 > w_ag.x2 and w.x1 < w_obs.x1),
            None,
        )
        amt_words = [
            w for w in header_words
            if w.text in ("Amount", "Unutilized", "Cost") and w.y1 >= r[0].y1 - 28 and w.y1 <= r[0].y1 + 20
        ]
        amt_left = [w for w in amt_words if w_ag.x2 < w.x1 < w_obs.x1]
        amt_right = [w for w in amt_words if w.x1 > w_obs.x2]
        body_slice = [rw for rw in rows[idx + 2 : idx + 35] if not join_words(rw).startswith("Recommendations")]

        cols: dict[str, tuple[float, float]] = {}
        cols["no"] = (65.0, (w_no.x2 + w_ag.x1) / 2.0)

        if amt_left:
            first_amt_x = min(w.x1 for w in amt_left)
            cols["agency"] = (cols["no"][1], first_amt_x - 15.0)
            if len([w for w in header_words if w.text in ("Total", "Unutilized") and w_ag.x2 < w.x1 < w_obs.x1]) >= 2:
                cols["amt1"] = (cols["agency"][1], cols["agency"][1] + 55.0)
                cols["amt2"] = (cols["amt1"][1], cols["amt1"][1] + 55.0)
                if w_proj:
                    obs_start = _find_gutter(body_slice, w_proj.x1 + 10, w_obs.x1, w_proj.x2 + 20.0)
                    cols["proj"] = (cols["amt2"][1], obs_start)
                    cols["obs"] = (obs_start, 560.0)
                else:
                    cols["obs"] = (cols["amt2"][1], 560.0)
            else:
                cols["amt1"] = (cols["agency"][1], w_obs.x1 - 55.0 if not w_proj else w_proj.x1 - 15.0)
                if w_proj:
                    obs_start = _find_gutter(body_slice, w_proj.x1 + 10, w_obs.x1, w_proj.x2 + 20.0)
                    cols["proj"] = (cols["amt1"][1], obs_start)
                    cols["obs"] = (obs_start, 560.0)
                else:
                    cols["obs"] = (cols["amt1"][1], 560.0)
        else:
            if w_proj:
                proj_start = _find_gutter(body_slice, w_ag.x2 - 5, w_proj.x1 + 10, (w_ag.x2 + w_proj.x1) / 2.0)
                obs_start = _find_gutter(body_slice, w_proj.x1 + 10, w_obs.x1, w_proj.x2 + 20.0)
                cols["agency"] = (cols["no"][1], proj_start)
                cols["proj"] = (proj_start, obs_start)
            else:
                obs_start = _find_gutter(body_slice, w_ag.x2 - 5, w_obs.x1, (w_ag.x2 + w_obs.x1) / 2.0 - 15.0)
                cols["agency"] = (cols["no"][1], obs_start)

            if amt_right:
                amt_start = min(w.x1 for w in amt_right) - 20.0
                cols["obs"] = (obs_start, amt_start)
                cols["amt1"] = (amt_start, 560.0)
            else:
                cols["obs"] = (obs_start, 560.0)

        return cols

    cur_account_cat = ""
    for offset, (_, _, words) in enumerate(pages):
        pdf_page = start_pg + offset
        rows = group_words_to_rows(words, y_tol=3.0)
        if not rows:
            continue

        # Detect major Part VII section transitions dynamically
        top_txt = " ".join(join_words(r) for r in rows[:6])
        if pdf_page > start_pg + 5 and mode == "ncr_obs" and "A. CASH" in " ".join(join_words(r) for r in rows):
            _flush_finding()
            mode = "common_financial"
            col_layout = None
        if pdf_page > start_pg + 5 and mode in ("ncr_obs", "common_financial") and "State Universities and Colleges" in top_txt:
            _flush_finding()
            mode = "regional_suc"
            col_layout = None
        if pdf_page > start_pg + 5 and "Stand-Alone Agencies" in top_txt:
            _flush_finding()
            mode = "regional_saa"
            saa_start_pg = pdf_page
            col_layout = None

        if mode == "ncr_obs":
            i = 0
            while i < len(rows):
                r = rows[i]
                txt = join_words(r)
                if not txt or (re.match(r"^\d{1,3}$", txt) and r[0].y1 > 750):
                    i += 1
                    continue

                # Check for numbered NCR category headline (1. .. 16. or 15.1 ..)
                m_cat = re.match(r"^(\d{1,2}(?:\.\d+)?)\.\s+(.+)", txt)
                if m_cat and r[0].x1 < 90.0 and not in_rec_table and not col_layout:
                    pass  # handled below too
                if m_cat and r[0].x1 < 90.0 and len(m_cat.group(2)) > 10:
                    _flush_finding()
                    col_layout = None
                    in_rec_table = False
                    cur_cat_no = m_cat.group(1)
                    # Collect wrapped headline paragraph lines
                    title_parts = [m_cat.group(2)]
                    j = i + 1
                    while j < len(rows):
                        nt = join_words(rows[j])
                        if (
                            not nt
                            or rows[j][0].x1 > 105.0
                            or re.match(r"^(No\.|Agency|Recommendations|Amount|\d{1,2}\.\d+)", nt)
                        ):
                            break
                        title_parts.append(nt)
                        j += 1
                    cur_cat_title = re.sub(r"\s+", " ", " ".join(title_parts)).strip()
                    i = j
                    continue

                # Sub-heading 15.1, 15.2, etc.
                m_sub = re.match(r"^(15\.\d+)\s+(.+)", txt)
                if m_sub and r[0].x1 < 90.0:
                    _flush_finding()
                    col_layout = None
                    in_rec_table = False
                    cur_cat_no = m_sub.group(1)
                    cur_cat_title = m_sub.group(2)
                    i += 1
                    continue

                if txt == "Recommendations" and r[0].x1 < 100.0:
                    _flush_finding()
                    in_rec_table = True
                    col_layout = None
                    i += 1
                    continue

                # Check for table header
                det = _detect_ncr_table_header(rows, i)
                if det is not None:
                    if "_rec_table" in det:
                        _flush_finding()
                        in_rec_table = True
                        col_layout = None
                    else:
                        in_rec_table = False
                        col_layout = det
                        # Skip immediate "(Million P)" sub-header line if present
                        if i + 1 < len(rows) and "(Million" in join_words(rows[i + 1]):
                            i += 1
                    i += 1
                    continue

                if in_rec_table or not col_layout:
                    i += 1
                    continue

                # Skip header/total lines inside table
                if txt in ("(Million ₱)", "Cost (Million ₱)") or txt.startswith("Total "):
                    if txt.startswith("Total ") and len(r) <= 4:
                        _flush_finding()
                    i += 1
                    continue

                # Extract cells by column x-bands
                no_band = col_layout["no"]
                no_w = [w for w in r if no_band[0] <= w.x1 < no_band[1] and re.match(r"^\d{1,3}$", w.text)]

                ag_w = [w for w in r if "agency" in col_layout and col_layout["agency"][0] <= w.x1 < col_layout["agency"][1]]
                pr_w = [w for w in r if "proj" in col_layout and col_layout["proj"][0] <= w.x1 < col_layout["proj"][1]]
                ob_w = [w for w in r if col_layout["obs"][0] <= w.x1 < col_layout["obs"][1]]
                cnt_w = [w for w in r if "count" in col_layout and col_layout["count"][0] <= w.x1 < col_layout["count"][1] and INT_OR_DASH_RE.match(w.text)]
                a1_w = [w for w in r if "amt1" in col_layout and col_layout["amt1"][0] <= w.x1 < col_layout["amt1"][1] and (NUM_RE.match(w.text) or w.text == "-")]
                a2_w = [w for w in r if "amt2" in col_layout and col_layout["amt2"][0] <= w.x1 < col_layout["amt2"][1] and (NUM_RE.match(w.text) or w.text == "-")]

                # Handle Cat 1-3 where same Agency has a second project row without repeating No.
                # Detect new project sub-row when agency is blank, no_w is blank, but amt1 appears alongside a new project/obs start
                is_new_subrow = (
                    not no_w
                    and not ag_w
                    and cur_rec is not None
                    and (a1_w or a2_w)
                    and cur_rec.get("amount_php") is not None
                    and (pr_w or ob_w)
                )

                if no_w:
                    _flush_finding()
                    amt1 = parse_amount(a1_w[-1].text, 1_000_000.0) if a1_w else None
                    amt2 = parse_amount(a2_w[-1].text, 1_000_000.0) if a2_w else None
                    cur_rec = {
                        "scope": "ncr_nga",
                        "cat_no": cur_cat_no,
                        "cat_title": cur_cat_title,
                        "agency_parts": [join_words(ag_w)] if ag_w else [],
                        "proj_parts": [join_words(pr_w)] if pr_w else [],
                        "obs_parts": [join_words(ob_w)] if ob_w else [],
                        "agency_count": parse_int_token(cnt_w[-1].text) if cnt_w else None,
                        "amount_php": amt2 if amt2 is not None else amt1,
                        "secondary_amount_php": amt1 if amt2 is not None else None,
                        "raw_amt": a1_w[-1].text if a1_w else None,
                        "page": pdf_page,
                    }
                elif is_new_subrow:
                    prev_ag = list(cur_rec["agency_parts"])
                    _flush_finding()
                    amt1 = parse_amount(a1_w[-1].text, 1_000_000.0) if a1_w else None
                    amt2 = parse_amount(a2_w[-1].text, 1_000_000.0) if a2_w else None
                    cur_rec = {
                        "scope": "ncr_nga",
                        "cat_no": cur_cat_no,
                        "cat_title": cur_cat_title,
                        "agency_parts": prev_ag,
                        "proj_parts": [join_words(pr_w)] if pr_w else [],
                        "obs_parts": [join_words(ob_w)] if ob_w else [],
                        "agency_count": parse_int_token(cnt_w[-1].text) if cnt_w else None,
                        "amount_php": amt2 if amt2 is not None else amt1,
                        "secondary_amount_php": amt1 if amt2 is not None else None,
                        "raw_amt": a1_w[-1].text if a1_w else None,
                        "page": pdf_page,
                    }
                elif cur_rec is not None:
                    if ag_w:
                        cur_rec["agency_parts"].append(join_words(ag_w))
                    if pr_w:
                        cur_rec["proj_parts"].append(join_words(pr_w))
                    if ob_w:
                        cur_rec["obs_parts"].append(join_words(ob_w))
                    if cnt_w and cur_rec["agency_count"] is None:
                        cur_rec["agency_count"] = parse_int_token(cnt_w[-1].text)
                    if a1_w and cur_rec["amount_php"] is None:
                        cur_rec["amount_php"] = parse_amount(a1_w[-1].text, 1_000_000.0)
                        cur_rec["raw_amt"] = a1_w[-1].text
                    if a2_w and cur_rec["secondary_amount_php"] is None:
                        # Swap so amount_php is primary (unutilized) if 2 cols
                        cur_rec["secondary_amount_php"] = cur_rec["amount_php"]
                        cur_rec["amount_php"] = parse_amount(a2_w[-1].text, 1_000_000.0)

                i += 1

        elif mode == "common_financial":
            for r in rows:
                txt = join_words(r)
                if not txt or (re.match(r"^\d{1,3}$", txt) and r[0].y1 > 750):
                    continue
                if txt.startswith("Common Audit") or txt.startswith("Agencies ") or txt.startswith("Condition ") or txt.startswith("No. ") or txt.startswith("(Million"):
                    continue
                if txt.startswith("Total ") or txt == "Total":
                    _flush_finding()
                    continue
                m_acc = re.match(r"^([A-I])\.\s+([A-Z\s,/()]+)$", txt)
                if m_acc and r[0].x1 < 120.0:
                    _flush_finding()
                    cur_account_cat = txt
                    continue
                if txt.startswith("Recommendations") or txt.startswith("The Auditors"):
                    _flush_finding()
                    continue

                # Lettered condition row: a., b., c., ... or sub-items a.1, a.2, etc.
                let_w = [w for w in r if 115.0 <= w.x1 < 152.0 and re.match(r"^(?:[a-z]\.|[a-z]\.\d+)$", w.text)]
                cond_start_x = (let_w[-1].x2 + 3.0) if let_w else 133.0
                cond_w = [w for w in r if cond_start_x <= w.x1 < 275.0]
                tot_cnt_w = [w for w in r if 435.0 <= w.x1 < 468.0 and INT_OR_DASH_RE.match(w.text)]
                tot_amt_w = [w for w in r if w.x1 >= 468.0 and (NUM_RE.match(w.text) or w.text == "-")]

                if let_w:
                    _flush_finding()
                    cur_rec = {
                        "scope": "common_financial",
                        "cat_no": cur_account_cat.split(".")[0] if "." in cur_account_cat else "",
                        "cat_title": cur_account_cat,
                        "agency_parts": [],
                        "proj_parts": [let_w[0].text],
                        "obs_parts": [join_words(cond_w)] if cond_w else [],
                        "agency_count": parse_int_token(tot_cnt_w[-1].text) if tot_cnt_w else None,
                        "amount_php": parse_amount(tot_amt_w[-1].text, 1_000_000.0) if tot_amt_w else None,
                        "raw_amt": tot_amt_w[-1].text if tot_amt_w else None,
                        "page": pdf_page,
                    }
                elif cur_rec is not None and cond_w and not txt.startswith("The Auditors"):
                    cur_rec["obs_parts"].append(join_words(cond_w))
                    if tot_cnt_w and cur_rec["agency_count"] is None:
                        cur_rec["agency_count"] = parse_int_token(tot_cnt_w[-1].text)
                    if tot_amt_w and cur_rec["amount_php"] is None:
                        cur_rec["amount_php"] = parse_amount(tot_amt_w[-1].text, 1_000_000.0)
                        cur_rec["raw_amt"] = tot_amt_w[-1].text

        elif mode == "regional_suc":
            for r in rows:
                txt = join_words(r)
                if not txt or (re.match(r"^\d{1,3}$", txt) and r[0].y1 > 750):
                    continue
                if txt.startswith("SIGNIFICANT") or txt.startswith("AND RECOMMENDATIONS") or txt.startswith("State Universities"):
                    continue
                if txt.startswith("Recommendations") or txt.startswith("The Auditors"):
                    _flush_finding()
                    mode = "regional_suc_recs"
                    break
                m_num = re.match(r"^(\d{1,2})\.\s+(.+)", txt)
                if m_num and r[0].x1 < 102.0:
                    _flush_finding()
                    cur_rec = {
                        "scope": "regional_suc",
                        "cat_no": f"SUC-{m_num.group(1)}",
                        "cat_title": "Regional SUCs Significant Audit Observations",
                        "agency_parts": [],
                        "proj_parts": [],
                        "obs_parts": [m_num.group(2)],
                        "amount_php": _parse_peso_from_text(m_num.group(2)),
                        "page": pdf_page,
                    }
                elif cur_rec is not None:
                    cur_rec["obs_parts"].append(txt)
                    if cur_rec["amount_php"] is None:
                        cur_rec["amount_php"] = _parse_peso_from_text(" ".join(cur_rec["obs_parts"]))

        elif mode == "regional_suc_recs":
            # Stop skipping once we hit Regional SAAs on p. 473
            continue

        elif mode == "regional_saa":
            saa_table_started = (pdf_page > saa_start_pg)
            for r in rows:
                txt = join_words(r)
                if not txt or (re.match(r"^\d{1,3}$", txt) and r[0].y1 > 750):
                    continue
                if re.match(r"^[A-B]\.\s+[A-Z ]+$", txt):
                    _flush_finding()
                    saa_table_started = True
                    cur_cat_no = txt.split(".")[0]
                    cur_cat_title = f"Regional SAAs - {txt}"
                    continue
                if not saa_table_started:
                    continue
                if "Common Audit" in txt or "Recommendations SAAs" in txt or "(in thousands)" in txt or "SIGNIFICANT AND" in txt:
                    continue

                obs_w = [w for w in r if w.x1 < 170.0]
                rec_w = [w for w in r if 170.0 <= w.x1 < 350.0]
                saa_w = [w for w in r if 350.0 <= w.x1 < 465.0]
                amt_w = [w for w in r if w.x1 >= 465.0 and (NUM_RE.match(w.text) or w.text == "-")]

                # Topic subheading row (e.g. "Cash and Cash Equivalents", "Cash Advance (CA) Management")
                # Do NOT flush if obs text starts with lowercase or '(' (continuation of previous observation)
                obs_t = join_words(obs_w)
                is_cont = bool(obs_t) and (obs_t[0].islower() or obs_t.startswith("("))
                if obs_w and not rec_w and not saa_w and not amt_w and not is_cont and (cur_rec is None or cur_rec.get("rec_parts")):
                    _flush_finding()
                    cur_rec = {
                        "scope": "regional_saa",
                        "cat_no": cur_cat_no,
                        "cat_title": cur_cat_title,
                        "agency_parts": [],
                        "proj_parts": [obs_t],
                        "obs_parts": [],
                        "rec_parts": [],
                        "amount_php": None,
                        "raw_amt": None,
                        "page": pdf_page,
                    }
                elif cur_rec is None:
                    cur_rec = {
                        "scope": "regional_saa",
                        "cat_no": cur_cat_no,
                        "cat_title": cur_cat_title,
                        "agency_parts": [join_words(saa_w)] if saa_w else [],
                        "proj_parts": [],
                        "obs_parts": [join_words(obs_w)] if obs_w else [],
                        "rec_parts": [join_words(rec_w)] if rec_w else [],
                        "amount_php": parse_amount(amt_w[-1].text, 1000.0) if amt_w else None,
                        "raw_amt": amt_w[-1].text if amt_w else None,
                        "page": pdf_page,
                    }
                else:
                    if obs_w:
                        cur_rec["obs_parts"].append(join_words(obs_w))
                    if rec_w:
                        cur_rec.setdefault("rec_parts", []).append(join_words(rec_w))
                    if saa_w:
                        cur_rec["agency_parts"].append(join_words(saa_w))
                    if amt_w:
                        val = parse_amount(amt_w[-1].text, 1000.0)
                        if cur_rec["amount_php"] is None:
                            cur_rec["amount_php"] = val
                            cur_rec["raw_amt"] = amt_w[-1].text
                        elif val is not None:
                            cur_rec["amount_php"] += val

    _flush_finding()
    conn.commit()

    by_scope = conn.execute(
        """SELECT scope, COUNT(*), COALESCE(SUM(amount_php), 0)
           FROM nga_audit_findings WHERE fiscal_year = ?
           GROUP BY scope""",
        (fiscal_year,),
    ).fetchall()
    return {
        "rows_inserted": inserted,
        "by_scope": [
            {"scope": s, "count": c, "sum_amount_php": a} for s, c, a in by_scope
        ],
    }


def parse_part8_prior_year_recs(
    pdf_path: Path,
    fiscal_year: int,
    conn: sqlite3.Connection,
    registry: EntityRegistry,
    page_range: tuple[int, int] | None = RECS_RANGE,
) -> dict:
    """Parse Part VIII Status of Implementation of Prior Years' Audit Recommendations."""
    if not page_range:
        return {"rows_inserted": 0, "skipped": True, "ncr_reconciliation": None, "arithmetic_mismatches": 0}
    start_pg = page_range[0]
    pages = pdftotext_bbox_pages(pdf_path, *page_range)
    inserted = 0

    scope = "ncr_cluster"
    cluster_or_region = "Cluster 1"
    # Column mode: '5col' (Total, I/C, REI, RES/REV, NRI) or '3col' (Total, Fully Implemented, Not Implemented)
    col_mode = "5col"
    col_x: list[float] = [198.0, 238.0, 272.0, 301.0, 333.0]
    remarks_min_x = 355.0

    cur_row: dict | None = None

    def _flush_rec() -> None:
        nonlocal cur_row, inserted
        if not cur_row or not cur_row["agency_parts"]:
            cur_row = None
            return
        raw_ag = re.sub(r"\s+", " ", " ".join(cur_row["agency_parts"])).strip()
        if not raw_ag or raw_ag.lower().startswith("total") or raw_ag.lower().startswith("sub-total"):
            cur_row = None
            return
        vals = cur_row["vals"]
        if cur_row["col_mode"] == "5col":
            tot, ic, rei, res, nri = vals[0], vals[1], vals[2], vals[3], vals[4]
            not_impl = rei + res + nri
        else:
            tot, ic, not_impl = vals[0], vals[1], vals[2]
            rei, res, nri = None, None, None

        impl_rate = round((ic / tot) * 100.0, 2) if tot > 0 else None
        remarks = re.sub(r"\s+", " ", " ".join(cur_row["remarks_parts"])).strip() or None
        aid = registry.resolve_agency(raw_ag)

        conn.execute(
            """INSERT INTO nga_prior_year_recs
               (fiscal_year, scope, cluster_or_region, raw_agency_name, agency_id,
                total_recs, implemented_closed, not_implemented_total,
                not_impl_reiterated, not_impl_restated, not_impl_not_reiterated,
                implementation_rate_pct, remarks, source_page)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            (
                fiscal_year,
                cur_row["scope"],
                cur_row["cluster_or_region"],
                raw_ag,
                aid,
                tot,
                ic,
                not_impl,
                rei,
                res,
                nri,
                impl_rate,
                remarks,
                cur_row["page"],
            ),
        )
        inserted += 1
        cur_row = None

    for offset, (_, _, words) in enumerate(pages):
        pdf_page = start_pg + offset
        # In CY 2025 pp. 502-504 are a redundant 3-col SUC summary; pp. 505-522 have full 18-region SUC detail
        if fiscal_year == 2025 and 502 <= pdf_page <= 504:
            _flush_rec()
            continue
        rows = group_words_to_rows(words, y_tol=3.0)
        if not rows:
            continue

        # Check page title for Regional SUCs or Regional SAAs
        top_txt = " ".join(join_words(r) for r in rows[:6])
        if "Stand-Alone Agencies" in top_txt:
            _flush_rec()
            scope = "regional_saa"
            cluster_or_region = "Regional SAAs"
        elif f"For Calendar Year {fiscal_year}" in top_txt or "State Universities and Colleges" in top_txt:
            _flush_rec()
            scope = "regional_suc"
            # Region is typically line 2
            for r in rows[:4]:
                rt = join_words(r)
                if re.match(r"^(Cordillera|Region\s+[IVX]+|National Capital|Negros Island|Bangsamoro)", rt, re.I):
                    cluster_or_region = rt
                    break

        # Detect column layout from headers on this page
        header_end = 0
        hdr_tot_x1, hdr_nri_x2 = None, None
        for idx, r in enumerate(rows[:18]):
            rt = join_words(r)
            if "I/C" in rt or ("REI" in rt and "NRI" in rt):
                col_mode = "5col"
                header_end = idx + 1
            if "Total" in rt and scope == "regional_suc":
                w_tot = next((w for w in r if w.text == "Total"), None)
                if w_tot and w_tot.x1 > 240.0:
                    hdr_tot_x1 = w_tot.x1
            if "NRI" in rt:
                w_nri = next((w for w in r if w.text == "NRI"), None)
                if w_nri:
                    hdr_nri_x2 = w_nri.x2
            if "Fully" in rt and "Implemented" in rt and "Not" in rt:
                col_mode = "3col"
                header_end = idx + 1
            if "(c = d" in rt or "(b)" in rt:
                header_end = idx + 1
            if "AGENCIES" in rt and "Recommen" in rt:
                header_end = idx + 1

        # Skip leading Cluster summary table on first page of Part VIII when "Details and discussion" follows
        start_idx = header_end
        if offset <= 2 and any("Details and discussion" in join_words(r) for r in rows):
            for idx, r in enumerate(rows):
                if "Details and discussion" in join_words(r):
                    start_idx = idx + 1
                    break
            # Find the second table header after "Details and discussion"
            for idx in range(start_idx, len(rows)):
                if "AGENCIES" in join_words(rows[idx]) or "REV" in join_words(rows[idx]):
                    start_idx = idx + 1

        # Cluster numeric x-centers on this page to align columns robustly
        data_rows = rows[start_idx:]
        if scope == "ncr_cluster":
            # In NCR, 5 numbers sit between x=180 and x=350; remarks sit >= 355
            num_words = [w for r in data_rows for w in r if 180.0 <= w.x1 < 355.0 and INT_OR_DASH_RE.match(w.text)]
            remarks_min_x = 355.0
            ag_min_x, ag_max_x = 90.0, 180.0
        elif scope == "regional_saa":
            num_words = [w for r in data_rows for w in r if 300.0 <= w.x1 < 515.0 and INT_OR_DASH_RE.match(w.text)]
            remarks_min_x = 520.0
            ag_min_x, ag_max_x = 92.0, 300.0
        else:
            # Regional SUCs: detect dynamic x-bounds from header words when available
            if col_mode == "3col":
                ag_max_x = (hdr_tot_x1 - 30.0) if hdr_tot_x1 else 375.0
                remarks_min_x = 615.0
                num_words = [w for r in data_rows for w in r if ag_max_x <= w.x1 < remarks_min_x and INT_OR_DASH_RE.match(w.text)]
                ag_min_x = 70.0
            else:
                ag_max_x = (hdr_tot_x1 - 30.0) if hdr_tot_x1 else 280.0
                remarks_min_x = (hdr_nri_x2 + 12.0) if hdr_nri_x2 else 550.0
                num_words = [w for r in data_rows for w in r if ag_max_x <= w.x1 < remarks_min_x and INT_OR_DASH_RE.match(w.text)]
                ag_min_x = 70.0

        # Cluster numeric x2 edges
        expected_cols = 5 if col_mode == "5col" else 3
        if num_words:
            edges = sorted((w.x1 + w.x2) / 2.0 for w in num_words)
            clusters: list[list[float]] = [[edges[0]]]
            for e in edges[1:]:
                if e - clusters[-1][-1] <= 18.0:
                    clusters[-1].append(e)
                else:
                    clusters.append([e])
            centers = [sum(c) / len(c) for c in clusters if len(c) >= 1]
            if len(centers) >= expected_cols:
                col_x = centers[:expected_cols]

        for r in data_rows:
            txt = join_words(r)
            if not txt or (re.match(r"^\d{1,3}$", txt) and r[0].y1 > 750):
                continue
            if txt.startswith("Status of Implementation") or txt.startswith("Reason/s for") or txt.startswith("Total Recommendations") or txt.startswith("Legend:") or txt.startswith("Percentage to Total"):
                if txt.startswith("Legend:") or txt.startswith("Percentage to Total"):
                    _flush_rec()
                continue
            if "(c = d" in txt or txt in ("I/C", "REI", "NRI", "REV", "RES/"):
                continue

            # Cluster / Region header inside body (NCR or Regional SAAs)
            if re.match(r"^Cluster\s+\d+", txt, re.I) and r[0].x1 < 110.0:
                _flush_rec()
                cluster_or_region = txt
                continue
            if scope == "regional_saa" and re.match(r"^Region\s+", txt, re.I) and r[0].x1 < 90.0:
                _flush_rec()
                cluster_or_region = txt
                continue

            if re.match(r"^(Total|TOTAL|Sub-total)\b", txt) and r[0].x1 < 120.0:
                _flush_rec()
                continue

            num_w = [w for w in r if ag_max_x <= w.x1 < remarks_min_x and INT_OR_DASH_RE.match(w.text)]
            # For NCR & SAAs, numbered items start with '1.' or '1' at x1 < 92
            if scope in ("ncr_cluster", "regional_saa"):
                item_num_w = [w for w in r if w.x1 < 92.0 and re.match(r"^\d{1,3}\.?$", w.text)]
                ag_w = [w for w in r if ag_min_x <= w.x1 < ag_max_x]
                rem_w = [w for w in r if w.x1 >= remarks_min_x]

                if item_num_w:
                    _flush_rec()
                    vals = [0] * expected_cols
                    if len(col_x) == expected_cols:
                        for w in num_w:
                            cx = (w.x1 + w.x2) / 2.0
                            idx = min(range(expected_cols), key=lambda k: abs(col_x[k] - cx))
                            vals[idx] = parse_int_token(w.text)
                    cur_row = {
                        "scope": scope,
                        "cluster_or_region": cluster_or_region,
                        "col_mode": col_mode,
                        "agency_parts": [join_words(ag_w)] if ag_w else [],
                        "vals": vals,
                        "has_nums": bool(num_w),
                        "remarks_parts": [join_words(rem_w)] if rem_w else [],
                        "page": pdf_page,
                    }
                elif cur_row is not None:
                    if ag_w:
                        cur_row["agency_parts"].append(join_words(ag_w))
                    if num_w and not cur_row["has_nums"] and len(col_x) == expected_cols:
                        vals = [0] * expected_cols
                        for w in num_w:
                            cx = (w.x1 + w.x2) / 2.0
                            idx = min(range(expected_cols), key=lambda k: abs(col_x[k] - cx))
                            vals[idx] = parse_int_token(w.text)
                        cur_row["vals"] = vals
                        cur_row["has_nums"] = True
                    if rem_w:
                        cur_row["remarks_parts"].append(join_words(rem_w))
            else:
                # Regional SUCs: no item number prefix; new row when ag_w starts and previous row already has_nums,
                # EXCEPT if ag_w is a wrapped acronym like "(DMMMSU)" or "(PSU)" without numbers.
                ag_w = [w for w in r if ag_min_x <= w.x1 < ag_max_x]
                rem_w = [w for w in r if w.x1 >= remarks_min_x]
                ag_txt = join_words(ag_w)
                is_wrapped_acr = bool(ag_txt) and ag_txt.startswith("(") and not num_w

                starts_new = bool(ag_w) and not is_wrapped_acr and (cur_row is None or cur_row["has_nums"])
                if starts_new:
                    _flush_rec()
                    vals = [0] * expected_cols
                    if num_w and len(col_x) == expected_cols:
                        for w in num_w:
                            cx = (w.x1 + w.x2) / 2.0
                            idx = min(range(expected_cols), key=lambda k: abs(col_x[k] - cx))
                            vals[idx] = parse_int_token(w.text)
                    cur_row = {
                        "scope": scope,
                        "cluster_or_region": cluster_or_region,
                        "col_mode": col_mode,
                        "agency_parts": [join_words(ag_w)],
                        "vals": vals,
                        "has_nums": bool(num_w),
                        "remarks_parts": [join_words(rem_w)] if rem_w else [],
                        "page": pdf_page,
                    }
                elif cur_row is not None:
                    if ag_w:
                        cur_row["agency_parts"].append(join_words(ag_w))
                    if num_w and not cur_row["has_nums"] and len(col_x) == expected_cols:
                        vals = [0] * expected_cols
                        for w in num_w:
                            cx = (w.x1 + w.x2) / 2.0
                            idx = min(range(expected_cols), key=lambda k: abs(col_x[k] - cx))
                            vals[idx] = parse_int_token(w.text)
                        cur_row["vals"] = vals
                        cur_row["has_nums"] = True
                    if rem_w:
                        cur_row["remarks_parts"].append(join_words(rem_w))

    _flush_rec()
    conn.commit()

    ncr_totals = conn.execute(
        """SELECT COUNT(*), SUM(total_recs), SUM(implemented_closed),
                  SUM(not_impl_reiterated), SUM(not_impl_restated), SUM(not_impl_not_reiterated)
           FROM nga_prior_year_recs WHERE fiscal_year = ? AND scope = 'ncr_cluster'""",
        (fiscal_year,),
    ).fetchone()
    arith_bad = conn.execute(
        """SELECT COUNT(*) FROM nga_prior_year_recs
           WHERE fiscal_year = ? AND (implemented_closed + not_implemented_total) != total_recs""",
        (fiscal_year,),
    ).fetchone()[0]

    return {
        "rows_inserted": inserted,
        "ncr_reconciliation": {
            "agencies": ncr_totals[0],
            "total_recs": ncr_totals[1],
            "published_total_recs": 12280 if fiscal_year == 2025 else None,
            "implemented_closed": ncr_totals[2],
            "published_implemented_closed": 6713 if fiscal_year == 2025 else None,
            "reiterated": ncr_totals[3],
            "published_reiterated": 2479 if fiscal_year == 2025 else None,
            "restated": ncr_totals[4],
            "published_restated": 933 if fiscal_year == 2025 else None,
            "not_reiterated": ncr_totals[5],
            "published_not_reiterated": 2155 if fiscal_year == 2025 else None,
        },
        "arithmetic_mismatches": arith_bad,
    }


def parse_vol1_audit(
    pdf_path: Path,
    fiscal_year: int,
    conn: sqlite3.Connection,
    registry: EntityRegistry,
    sections: dict | None = None,
) -> dict:
    """Run all Volume I parsers in sequence (Annex A -> Opinions -> Findings -> Prior-Year Recs)."""
    if sections is None:
        annex_range = ANNEX_A_RANGE
        opinions_range = OPINIONS_RANGE
        findings_range = FINDINGS_RANGE
        recs_range = RECS_RANGE
    else:
        annex_range = sections.get("annex_a")
        opinions_range = sections.get("opinions")
        findings_range = sections.get("findings")
        recs_range = sections.get("prior_recs")

    annex_count = parse_annex_a(pdf_path, conn, registry, page_range=annex_range)
    registry.seed_curated_aliases()
    opinions_res = parse_part6_opinions(pdf_path, fiscal_year, conn, registry, page_range=opinions_range)
    findings_res = parse_part7_findings(pdf_path, fiscal_year, conn, registry, page_range=findings_range)
    recs_res = parse_part8_prior_year_recs(pdf_path, fiscal_year, conn, registry, page_range=recs_range)
    return {
        "annex_a_agencies": annex_count,
        "part6_opinions": opinions_res,
        "part7_findings": findings_res,
        "part8_prior_year_recs": recs_res,
    }
