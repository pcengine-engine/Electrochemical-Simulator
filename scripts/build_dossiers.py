"""Optional PDF build: python -m pip install -r docs/requirements.txt.
Run with a Python environment containing ReportLab; not needed to run the app.
"""
from pathlib import Path
from html import escape
from reportlab.platypus import SimpleDocTemplate,Paragraph,Preformatted
from reportlab.lib.styles import getSampleStyleSheet,ParagraphStyle
from reportlab.lib import colors
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont


def build(source,target,title,release="MVP 0.2"):
    # Prefer DejaVu for mathematical glyphs; document builder is tested on Linux.
    fontroot=Path('/usr/share/fonts/truetype/dejavu')
    for name,filename in [('D','DejaVuSans.ttf'),('DB','DejaVuSans-Bold.ttf'),('DM','DejaVuSansMono.ttf')]:pdfmetrics.registerFont(TTFont(name,str(fontroot/filename)))
    styles=getSampleStyleSheet()
    for name,font,size,leading in [('BodyD','D',9,14),('TitleD','DB',19,25),('HeadD','DB',12,18),('CodeD','DM',8,12)]:
        styles.add(ParagraphStyle(name=name,fontName=font,fontSize=size,leading=leading,spaceAfter=9,spaceBefore=10 if name=='HeadD' else 0))
    story=[];block=[]
    def flush():
        if block:story.append(Preformatted('\n'.join(block),styles['CodeD']));block.clear()
    for line in source.read_text().splitlines():
        if line.startswith('    '):block.append(line[4:]);continue
        flush()
        if not line or line.startswith('|---'):continue
        if line.startswith('# '):story.append(Paragraph(escape(line[2:]),styles['TitleD']))
        elif line.startswith('## '):story.append(Paragraph(escape(line[3:]),styles['HeadD']))
        else:story.append(Paragraph(escape(line.strip('|').replace('|',' — ')),styles['BodyD']))
    flush()
    def footer(canvas,doc):
        canvas.setFont('D',8);canvas.setFillColor(colors.grey);canvas.drawString(42,25,f'PHYSIMESH • {release} • Exploratory scientific software');canvas.drawRightString(553,25,str(doc.page))
    SimpleDocTemplate(str(target),rightMargin=42,leftMargin=42,topMargin=40,bottomMargin=45,title=title,author='PhysiCore Engine — implementation report').build(story,onFirstPage=footer,onLaterPages=footer)

if __name__=='__main__':
    root=Path(__file__).resolve().parents[1]
    build(root/'docs/MATHEMATICAL_DOSSIER_MVP02.md',root/'docs/PHYSIMESH_Mathematical_Dossier_MVP02.pdf','PHYSIMESH MVP 0.2 Mathematical Dossier')
    build(root/'DELIVERY_MVP02.md',root/'docs/PHYSIMESH_MVP02_Delivery_Report.pdf','PHYSIMESH MVP 0.2 Delivery Report')
