from __future__ import annotations

from html import escape

from core.comparer import ClauseChange, TableChange
from core.risk import RiskTag, assess_clause, assess_table, describe

_CSS = """
body{font-family:Segoe UI,Arial,sans-serif;margin:24px;color:#1f2933;background:#fff}
h1{font-size:22px;margin:0 0 4px}
h2{font-size:17px;margin:28px 0 8px}
.sub{color:#52606d;font-size:13px;margin-bottom:16px}
table.sum{border-collapse:collapse;width:100%;font-size:13px}
table.sum th,table.sum td{border:1px solid #cbd2d9;padding:6px 8px;text-align:left;vertical-align:top}
table.sum th{background:#f0f4f8}
.card{border:1px solid #cbd2d9;border-radius:6px;margin:14px 0;overflow:hidden}
.card-head{background:#f0f4f8;padding:8px 12px;font-weight:600;display:flex;gap:8px;flex-wrap:wrap;align-items:center}
.cols{display:flex}
.col{flex:1;padding:10px 12px;white-space:pre-wrap;line-height:1.5;min-width:0;overflow-wrap:anywhere}
.col+.col{border-left:1px solid #cbd2d9}
.col-title{font-size:11px;text-transform:uppercase;color:#7b8794;margin-bottom:4px}
.empty{color:#9aa5b1;font-style:italic}
.risks{padding:8px 12px;border-top:1px solid #e4e7eb;font-size:13px}
del{background:#ffd6d6;color:#8a1c1c;text-decoration:line-through}
ins{background:#d4f5dd;color:#13622b;text-decoration:none}
.badge{font-size:11px;font-weight:600;padding:2px 8px;border-radius:10px;color:#fff}
.added{background:#2f9e44}.removed{background:#d9480f}.modified{background:#e8a500}.moved{background:#5c7cfa}.renumbered{background:#0c8599}
.high{background:#c92a2a}.medium{background:#e8a500}
.tag{display:inline-block;margin:2px 6px 2px 0}
a{color:#1c4fd8;text-decoration:none}
"""

_SCRIPT = """
document.addEventListener("click", function (event) {
  var link = event.target.closest("a[href^='#']");
  if (!link) return;
  event.preventDefault();
  var target = document.getElementById(link.getAttribute("href").slice(1));
  if (target) target.scrollIntoView({behavior: "smooth", block: "start"});
});
"""

_STATUS_LABEL = {
    "added": "Added",
    "removed": "Removed",
    "modified": "Modified",
    "moved": "Moved",
    "renumbered": "Renumbered",
}


def _anchor(index: int) -> str:
    return f"change-{index}"


def _badge(text: str, css_class: str) -> str:
    return f'<span class="badge {css_class}">{escape(text)}</span>'


def _side_html(change: ClauseChange) -> tuple[str, str]:
    if change.status == "added":
        return (
            '<span class="empty">(not in Document A)</span>',
            f"<ins>{escape(change.new_text)}</ins>",
        )
    if change.status == "removed":
        return (
            f"<del>{escape(change.old_text)}</del>",
            '<span class="empty">(not in Document B)</span>',
        )
    if change.status == "moved" or not change.inline:
        return escape(change.old_text), escape(change.new_text)

    left: list[str] = []
    right: list[str] = []
    for op, old, new in change.inline:
        if op == "equal":
            left.append(escape(old))
            right.append(escape(new))
        else:
            if old:
                left.append(f"<del>{escape(old)}</del>")
            if new:
                right.append(f"<ins>{escape(new)}</ins>")
    return " ".join(left), " ".join(right)


def _tags_html(tags: list[RiskTag]) -> str:
    return "".join(
        f'<span class="tag">{_badge(tag.level.upper(), tag.level)} {escape(describe(tag))}</span>'
        for tag in tags
    )


def _clause_card(index: int, change: ClauseChange, tags: list[RiskTag]) -> str:
    badges = _badge(_STATUS_LABEL[change.status], change.status)
    if change.moved and change.status == "modified":
        badges += " " + _badge("Moved", "moved")
    left, right = _side_html(change)
    risks = f'<div class="risks">{_tags_html(tags)}</div>' if tags else ""
    return (
        f'<div class="card" id="{_anchor(index)}">'
        f'<div class="card-head">{escape(change.key)} {badges}</div>'
        f'<div class="cols">'
        f'<div class="col"><div class="col-title">Document A</div>{left}</div>'
        f'<div class="col"><div class="col-title">Document B</div>{right}</div>'
        f"</div>{risks}</div>"
    )


def _table_row(change: TableChange, tags: list[RiskTag]) -> str:
    where = f"Table {change.table + 1}"
    if change.row is not None:
        where += f", row {change.row + 1}"
    if change.col is not None:
        where += f", col {change.col + 1}"
    old = f"<del>{escape(change.old)}</del>" if change.old else ""
    new = f"<ins>{escape(change.new)}</ins>" if change.new else ""
    kind = change.kind.replace("_", " ")
    return (
        f"<tr><td>{escape(where)}</td><td>{escape(kind)}</td>"
        f"<td>{old}</td><td>{new}</td><td>{_tags_html(tags)}</td></tr>"
    )


def render_report(
    name_a: str,
    name_b: str,
    clause_changes: list[ClauseChange],
    table_changes: list[TableChange],
) -> str:
    clause_tags = [assess_clause(change) for change in clause_changes]
    table_tags = [assess_table(change) for change in table_changes]

    summary_rows = []
    for i, (change, tags) in enumerate(zip(clause_changes, clause_tags)):
        status = _badge(_STATUS_LABEL[change.status], change.status)
        if change.moved and change.status == "modified":
            status += " " + _badge("Moved", "moved")
        summary_rows.append(
            f'<tr><td><a href="#{_anchor(i)}">{escape(change.key)}</a></td>'
            f"<td>{status}</td><td>{_tags_html(tags)}</td></tr>"
        )
    summary = (
        '<table class="sum"><tr><th>Section</th><th>Status</th><th>Risk flags</th></tr>'
        + "".join(summary_rows)
        + "</table>"
        if summary_rows
        else '<p class="empty">No section changes found.</p>'
    )

    cards = "".join(
        _clause_card(i, change, tags)
        for i, (change, tags) in enumerate(zip(clause_changes, clause_tags))
    )

    if table_changes:
        table_html = (
            '<table class="sum"><tr><th>Location</th><th>Change</th>'
            "<th>Old</th><th>New</th><th>Risk flags</th></tr>"
            + "".join(_table_row(c, t) for c, t in zip(table_changes, table_tags))
            + "</table>"
        )
    else:
        table_html = '<p class="empty">No table changes found.</p>'

    high = sum(
        1 for tags in clause_tags + table_tags for tag in tags if tag.level == "high"
    )

    return (
        "<!DOCTYPE html><html><head><meta charset='utf-8'>"
        "<title>Sypare Comparison Report</title>"
        f"<style>{_CSS}</style></head><body>"
        "<h1>Sypare Comparison Report</h1>"
        f'<div class="sub">{escape(name_a)} vs {escape(name_b)} | '
        f"{len(clause_changes)} section changes | {len(table_changes)} table changes | "
        f"{high} high-risk flags</div>"
        f"<h2>Changes at a glance</h2>{summary}"
        f"<h2>Section details</h2>{cards or '<p class="empty">Nothing to show.</p>'}"
        f"<h2>Table changes</h2>{table_html}"
        f"<script>{_SCRIPT}</script></body></html>"
    )
