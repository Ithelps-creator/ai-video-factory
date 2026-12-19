"""Render a local overnight quota interruption report from JSON on stdin."""
from datetime import datetime
from html import escape
import json
from pathlib import Path
import sys
import tempfile

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer


FONT_COLOR = colors.HexColor("#17242D")
ACCENT = colors.HexColor("#17645E")
TITLE = ParagraphStyle("Title", fontName="Helvetica-Bold", fontSize=28, leading=32,
                       textColor=FONT_COLOR, spaceAfter=16)
HEADING = ParagraphStyle("Heading", fontName="Helvetica-Bold", fontSize=12, leading=16,
                         textColor=ACCENT, spaceBefore=13, spaceAfter=4, keepWithNext=True)
BODY = ParagraphStyle("Body", fontName="Helvetica", fontSize=10.5, leading=15,
                      textColor=FONT_COLOR, spaceAfter=5)


def local_time(text):
    try:
        return datetime.fromisoformat(text).strftime("%d %b %Y, %H:%M:%S IST")
    except ValueError:
        return text


def footer(canvas, doc):
    canvas.setStrokeColor(colors.HexColor("#C7D5D4"))
    canvas.line(48,36,A4[0]-48,36)
    canvas.setFont("Helvetica",9)
    canvas.setFillColor(ACCENT)
    canvas.drawString(48,23,"AI Video Factory")
    canvas.drawRightString(A4[0]-48,23,f"Page {doc.page}")


def render(payload, output):
    story = [Paragraph("Overnight quota interruption",TITLE)]
    for label,key in (("Paused","interrupted"),("Next retry","resume"),("Window cutoff","cutoff")):
        story.append(Paragraph(f"<b>{label}</b><br/>{escape(local_time(payload[key]))}",BODY))
    story.append(Spacer(1,4))
    for heading,entries in payload["sections"].items():
        story.append(Paragraph(escape(heading),HEADING))
        for text in entries or ["No verified entry recorded for this interval."]:
            story.append(Paragraph(escape(text),BODY,bulletText="•" if entries else None))
    story.append(Paragraph("Local execution log",HEADING))
    story.append(Paragraph(escape(payload["log"] or "No log path recorded."),BODY))
    with tempfile.NamedTemporaryFile(dir=output.parent,suffix=".pdf",delete=False) as temporary:
        staged = Path(temporary.name)
    try:
        doc = SimpleDocTemplate(str(staged),pagesize=A4,leftMargin=48,rightMargin=48,
                                topMargin=48,bottomMargin=54,title="Overnight quota interruption")
        doc.build(story,onFirstPage=footer,onLaterPages=footer)
        staged.replace(output)
    finally:
        staged.unlink(missing_ok=True)


if __name__ == "__main__":
    render(json.load(sys.stdin),Path(sys.argv[1]))
