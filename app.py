from __future__ import annotations

import html
import tempfile
from datetime import datetime
from pathlib import Path

import gradio as gr

from core.parser import ParserError
from core.pipeline import run_comparison


def _viewer(report_html: str) -> str:
    srcdoc = html.escape(report_html, quote=True)
    return (
        f'<iframe srcdoc="{srcdoc}" '
        'style="width:100%;height:80vh;border:1px solid #cbd2d9;border-radius:6px">'
        "</iframe>"
    )


def _save_report(report_html: str) -> str:
    folder = Path(tempfile.mkdtemp(prefix="sypare_"))
    name = f"sypare_report_{datetime.now():%Y%m%d_%H%M%S}.html"
    path = folder / name
    path.write_text(report_html, encoding="utf-8")
    return str(path)


def _reset():
    return None, None, False, True, True, True, "", "", None


def compare(file_a, file_b, ignore_case, ignore_ws, strip_hf, tables_separate):
    if not file_a or not file_b:
        raise gr.Error("Please upload both Document A and Document B.")
    try:
        result = run_comparison(
            file_a,
            file_b,
            ignore_case=ignore_case,
            ignore_whitespace=ignore_ws,
            strip_headers_footers=strip_hf,
            tables_separate=tables_separate,
        )
    except ParserError as exc:
        raise gr.Error(str(exc))

    status = (
        f"**Done.** {result.clause_count} section changes, "
        f"{result.table_count} table changes."
    )
    return status, _viewer(result.html), _save_report(result.html)


_SUPPORTED_TYPES = [
    ".pdf",
    ".docx",
    ".pptx",
    ".txt",
    ".md",
    ".xlsx",
    ".csv",
    ".html",
    ".htm",
    ".json",
    ".xml",
    ".png",
    ".jpg",
    ".jpeg",
]

with gr.Blocks(title="Sypare", analytics_enabled=False) as demo:
    gr.Markdown("# Sypare\nVisual Document Engine and Academic Change Tracker")

    with gr.Row():
        file_a = gr.File(
            label="Document A (original)", file_types=_SUPPORTED_TYPES
        )
        file_b = gr.File(
            label="Document B (revised)", file_types=_SUPPORTED_TYPES
        )

    with gr.Row():
        ignore_case = gr.Checkbox(label="Ignore upper/lower case", value=False)
        ignore_ws = gr.Checkbox(
            label="Ignore extra whitespace and blank lines", value=True
        )
        strip_hf = gr.Checkbox(
            label="Ignore headers, footers and page numbers", value=True
        )
        tables_separate = gr.Checkbox(
            label="Show table edits only in the Table section", value=True
        )

    run = gr.Button("Compare documents", variant="primary")
    reset = gr.Button("Clear / Reset", variant="secondary")
    status = gr.Markdown()
    viewer = gr.HTML()
    download = gr.File(label="Download report (standalone HTML)")

    run.click(
        compare,
        inputs=[file_a, file_b, ignore_case, ignore_ws, strip_hf, tables_separate],
        outputs=[status, viewer, download],
    )
    reset.click(
        _reset,
        inputs=None,
        outputs=[
            file_a,
            file_b,
            ignore_case,
            ignore_ws,
            strip_hf,
            tables_separate,
            status,
            viewer,
            download,
        ],
    )


if __name__ == "__main__":
    demo.launch(server_name="127.0.0.1", inbrowser=True)
