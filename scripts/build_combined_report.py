from pathlib import Path
from textwrap import wrap
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib.backends.backend_pdf import PdfPages

root=Path(__file__).resolve().parents[1]
out=root/'output/pdf/PHYSIMESH-Combined-Integration-Report.pdf'
navy='#173243'; teal='#007d78'; grey='#415362'; light='#eef5f5'

def page(pdf,number,kicker,title,intro,sections):
    fig=plt.figure(figsize=(8.27,11.69),facecolor='white')
    fig.text(.1,.94,kicker,fontsize=10,color=teal,weight='bold')
    fig.text(.1,.9,title,fontsize=24,color=navy,weight='bold')
    y=.853
    def paragraph(text,size=10.5,color=grey,weight='normal',width=84,space=.016):
        nonlocal y
        lines=wrap(text,width=width,break_long_words=False,break_on_hyphens=False)
        for line in lines:
            fig.text(.1,y,line,fontsize=size,color=color,weight=weight,va='top'); y-=.020
        y-=space
    paragraph(intro,width=84,space=.023)
    for heading,body in sections:
        fig.text(.1,y,heading,fontsize=14,color=teal,weight='bold',va='top'); y-=.034
        for text in body: paragraph(text,width=84,space=.012)
    assert y>.075,(number,y)
    fig.add_artist(plt.Line2D([.1,.9],[.075,.075],color='#b6c8c8',transform=fig.transFigure))
    fig.text(.1,.045,'PHYSIMESH  /  INTERNAL ENGINEERING REPORT',fontsize=8,color=grey)
    fig.text(.9,.045,f'{number:02d}',fontsize=8,color=grey,ha='right'); pdf.savefig(fig); plt.close(fig)

with PdfPages(out) as pdf:
    page(pdf,1,'INTEGRATION OVERVIEW','PHYSIMESH Combined',
         'Generalized Beta is the application base. Main contributes formulation intelligence, held-out cyclic voltammetry, the original research workbench, examples, tests and historical evidence.',[
        ('Source baseline', ['Generalized Beta local commit d864c0e; Main commit 355411e. 2,105 Main-only tracked files added. Both original project directories are preserved.']),
        ('Retained Beta functionality', ['React/TypeScript workbench, local authenticated FastAPI and Node gateway, persistent scientific worker and job history, cancellation, canonical results and reports, generalized formal and constant-activity CV.', 'Dedicated oil-in-water, water-in-oil and bicontinuous microemulsion models remain available, including phase-specific diffusion, partition, interfacial exchange and 3D visualization.']),
        ('Imported Main functionality', ['Chemical identity recognition, ranking, compatibility review, context-matched property evidence, immutable consent and replay. Held-out scan-rate fitting and scoring, matched blanks, waveform and peak errors, replicate variability and ZIP replay.', 'The standalone Alpha scientific workbench, CLI, numerical verification, examples and historical test evidence are retained. TMAP-TEMPO F2 and TEMPO-P F2 cases are stored under examples/tempo_test_cases.']),
        ('Application launch', ['React: http://127.0.0.1:5174  |  guided Streamlit: http://127.0.0.1:8712. Run scripts/launch_combined.ps1 on Windows with WSL Ubuntu and a prepared Linux Python environment.'])])
    page(pdf,2,'SCIENTIFIC WORKFLOW','Integrated functions',
         'The new React pages call the existing scientific functions through authenticated, allowlisted local endpoints. Scientific decisions are reproduced server-side.',[
        ('Chemical formulation', ['Identity lookup and role confirmation; inspect multiple candidate formulations, explicit composition basis, reaction conventions, missing requirements, source conditions, property evidence and ranking.', 'review, confirm, replay_bundle and verify_bundle in the Main formulation subsystem implement immutable selections. The API rebuilds the report from the typed request and verifies its digest. The browser downloads the exact serialized evidence.']),
        ('Held-out validation', ['validate_heldout fits electron-transfer kinetics and EC loss using training scan rates only. An entire chosen rate, including replicates, stays outside training. It reports waveform RMSE, MAE, peak errors, observed and predicted traces, residuals and replicate standard deviation.', 'New API routes under /v1/integration/heldout load the synthetic reference or accept embedded CSV and configuration JSON. A bounded Linux subprocess uses the shared scientific worker slot. Export retains the original scans, configuration and result in a replayable ZIP.']),
        ('Execution boundary', ['The Main formulation handoff runs the exact authorized closed reference through the retained Beta job service. Generalized and microemulsion requests continue to use Beta authorization. A candidate review by itself cannot authorize a new physical model.']),
        ('Scientific status', ['Independent experimental validation remains open. Formulation phase behavior, property applicability and electrochemical stability require evidence for each target chemistry. Predictive authorization remains false.'])])
    page(pdf,3,'VERIFICATION AND LIMITATIONS','Testing status',
         'Recorded checks are distinguished from interrupted or historical qualification evidence. All delivered feature claims are limited to the tested software paths.',[
        ('Executed checks', ['Focused merged Python suite: 43 tests and 6 subtests passed (formulation intelligence, held-out CV and dedicated microemulsion models). The final new API suite passed all 3 tests, including exact evidence replay and held-out execution. React TypeScript/Vite build passed; all 7 Node unit tests passed.', 'The corrected frontend builds after server-side digest serialization changes. Live research browser acceptance and microemulsion browser checks passed. Both TEMPO cases ran (901 points each). The retained Beta live API passed 2 of 3 tests; the uncertainty job failed with SQLITE_PROTOCOL on WSL.']),
        ('Full regression and qualification', ['Full Linux regression completed: 1,020 passed, 7 failed, 1 skipped; 6 subtests passed (19 min 30 s). Five failures concern stale Alpha source-bound acceptance/reference artifacts. Two WSL fencing tests failed (parent-death and memory-limit checks).', 'A fresh source-matched mandatory acceptance certificate was generated from the completed JUnit (19 passed, 1 conditional skip). The previous certificate is retained. Historical reference and optimizer reports still require fresh numerical qualification. WSL resource-limit enforcement requires further verification.']),
        ('Operational scope', ['React and the authenticated job service require Linux Python 3.12 with util-linux and Node 22 on Windows or Linux. The current launcher uses an existing Linux research virtual environment and native Linux SQLite state. The standalone Main workbench remains available independently.']),
        ('Evidence and documentation', ['docs/combined-integration.md; docs/formulation_intelligence.md; examples/heldout_cv/README.md; docs/generalized-beta.md; docs/microemulsion/MICROEMULSION_IMPLEMENTATION_REPORT.md. Regression logs and browser screenshots are under .runtime.'])])
print(out)
