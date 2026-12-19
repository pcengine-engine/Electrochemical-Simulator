"""Render the evidence report and a landscape equation table; optional ReportLab."""
import csv,sys
from pathlib import Path
from html import escape
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
from scripts.build_dossiers import build
from reportlab.platypus import SimpleDocTemplate,LongTable,Paragraph,TableStyle
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.pagesizes import landscape,A4
from reportlab.lib import colors


def main():
    build(ROOT/'docs/PENG_EQUATION_AUDIT.md',ROOT/'docs/PHYSIMESH_Peng_Verification_Validation_Audit.pdf','PHYSIMESH Peng A/C/E Numerical and Validation Audit')
    rows=list(csv.DictReader((ROOT/'results/peng_audit/equation_traceability.csv').open()))
    style=ParagraphStyle('audit_table',fontName='D',fontSize=7,leading=10,splitLongWords=True)
    head=ParagraphStyle('audit_head',fontName='DB',fontSize=7,leading=10,textColor=colors.white)
    keys=['equation','relation','implementation','inputs','outputs','executed_test_or_evidence','remaining_errors_or_limits']
    names=['Equation','Relation','Implementation','Inputs','Outputs','Executed checks / evidence','Remaining errors / limits']
    data=[[Paragraph(escape(n),head) for n in names]]
    for row in rows:data.append([Paragraph(escape(row[k]),style) for k in keys])
    table=LongTable(data,colWidths=[65,110,130,95,80,145,145],repeatRows=1,hAlign='LEFT')
    table.setStyle(TableStyle([('BACKGROUND',(0,0),(-1,0),colors.HexColor('#153d55')),('VALIGN',(0,0),(-1,-1),'TOP'),('GRID',(0,0),(-1,-1),.3,colors.lightgrey),('ROWBACKGROUNDS',(0,1),(-1,-1),[colors.white,colors.HexColor('#f0f4f7')]),('LEFTPADDING',(0,0),(-1,-1),4),('RIGHTPADDING',(0,0),(-1,-1),4),('TOPPADDING',(0,0),(-1,-1),5),('BOTTOMPADDING',(0,0),(-1,-1),5)]))
    def footer(canvas,doc):
        canvas.setFont('D',7);canvas.drawString(28,18,'PHYSIMESH MVP 0.2 — equation/code/verification traceability; see report for validation limits');canvas.drawRightString(810,18,str(doc.page))
    SimpleDocTemplate(str(ROOT/'docs/PHYSIMESH_Peng_Equation_Table.pdf'),pagesize=landscape(A4),leftMargin=28,rightMargin=28,topMargin=26,bottomMargin=30,title='PHYSIMESH Equation Verification Table').build([table],onFirstPage=footer,onLaterPages=footer)
    print('Audit PDF and equation-table PDF rendered')

if __name__=='__main__':main()
