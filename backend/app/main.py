import csv
import io
import json
import os
import shutil
import uuid
from datetime import datetime
from pathlib import Path
from typing import List, Optional

from fastapi import Depends, FastAPI, File, Form, HTTPException, UploadFile, BackgroundTasks, Request, Response
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import StreamingResponse
from jose import jwt
from pydantic import BaseModel, EmailStr
from sqlalchemy.orm import Session
from slowapi import Limiter
from slowapi.util import get_remote_address
from slowapi.middleware import SlowAPIMiddleware

from docx import Document as WordDocument
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer

from .db import Base, engine, get_db, SessionLocal
from . import models
from .auth import create_token, current_user, hash_password, verify_password
from .services.extraction import extract_text, chunk_text
from .services.analysis import basic_verdict, llm_verdict, risk_level, load_framework

Base.metadata.create_all(bind=engine)
app = FastAPI(title="ComplyIndia API", version="1.0.0")
limiter = Limiter(key_func=get_remote_address)
app.state.limiter = limiter
app.add_middleware(SlowAPIMiddleware)
app.add_middleware(CORSMiddleware, allow_origins=[os.getenv("FRONTEND_URL","http://localhost:3000")], allow_credentials=True, allow_methods=["*"], allow_headers=["*"])

UPLOAD_DIR = Path(os.getenv("UPLOAD_DIR","./uploads"))
UPLOAD_DIR.mkdir(parents=True, exist_ok=True)
MAX_SIZE = 10 * 1024 * 1024

class Register(BaseModel):
    name: str
    email: EmailStr
    password: str
class Login(BaseModel):
    email: EmailStr
    password: str
class OrgIn(BaseModel):
    name: str
    industry: str = "Technology"
    size: str = "1-50"
    processes_personal_data: bool = True
    regulated_financial: bool = False
class AssessmentIn(BaseModel):
    name: str
    frameworks: list[str]
class RiskIn(BaseModel):
    title: str
    owner: str = ""
    due_date: str = ""
    status: str = "Open"
    likelihood: int = 3
    impact: int = 3
class TaskIn(BaseModel):
    title: str
    status: str = "To Do"
    owner: str = ""
class PolicyIn(BaseModel):
    title: str
    content: str = ""
class ChatIn(BaseModel):
    assessment_id: int
    question: str

def org_for(user, db):
    membership = db.query(models.Membership).filter(models.Membership.user_id == user.id).first()
    if not membership: raise HTTPException(404, "Create or join an organization first")
    return db.query(models.Organization).filter(models.Organization.id == membership.organization_id).first()

@app.get("/health")
def health():
    return {"status":"ok","service":"ComplyIndia","time":datetime.utcnow().isoformat()}

@app.post("/api/v1/auth/register")
def register(payload: Register, response: Response, db: Session = Depends(get_db)):
    if db.query(models.User).filter(models.User.email == payload.email).first():
        raise HTTPException(409,"Email already registered")
    user = models.User(name=payload.name,email=str(payload.email),password_hash=hash_password(payload.password))
    db.add(user); db.flush()
    org = models.Organization(name=f"{payload.name}'s Organization")
    db.add(org); db.flush()
    db.add(models.Membership(user_id=user.id,organization_id=org.id,role="Owner"))
    db.commit()
    response.set_cookie("comply_token",create_token(user.id),httponly=True,samesite="lax",secure=os.getenv("COOKIE_SECURE","false").lower()=="true")
    return {"id":user.id,"name":user.name,"email":user.email}

@app.post("/api/v1/auth/login")
def login(payload: Login, response: Response, db: Session = Depends(get_db)):
    user = db.query(models.User).filter(models.User.email == str(payload.email)).first()
    if not user or not verify_password(payload.password,user.password_hash): raise HTTPException(401,"Invalid email or password")
    response.set_cookie("comply_token",create_token(user.id),httponly=True,samesite="lax",secure=os.getenv("COOKIE_SECURE","false").lower()=="true")
    return {"id":user.id,"name":user.name,"email":user.email}

@app.post("/api/v1/auth/demo")
def demo(response: Response, db: Session = Depends(get_db)):
    user = db.query(models.User).filter(models.User.email=="demo@complyindia.local").first()
    if not user:
        user = models.User(name="Demo User",email="demo@complyindia.local",password_hash=hash_password("demo123"))
        db.add(user); db.flush()
        org = models.Organization(name="Acme Consulting",industry="Consulting",processes_personal_data=True)
        db.add(org); db.flush()
        db.add(models.Membership(user_id=user.id,organization_id=org.id,role="Owner"))
        db.commit()
    response.set_cookie("comply_token",create_token(user.id),httponly=True,samesite="lax",secure=False)
    return {"id":user.id,"name":user.name,"email":user.email}

@app.post("/api/v1/auth/logout")
def logout(response: Response):
    response.delete_cookie("comply_token")
    return {"ok":True}

@app.get("/api/v1/auth/me")
def me(user=Depends(current_user), db: Session=Depends(get_db)):
    org = org_for(user,db)
    return {"id":user.id,"name":user.name,"email":user.email,"organization":org and {"id":org.id,"name":org.name,"industry":org.industry}}

@app.put("/api/v1/orgs")
def update_org(payload: OrgIn, user=Depends(current_user), db: Session=Depends(get_db)):
    org=org_for(user,db)
    for k,v in payload.model_dump().items(): setattr(org,k,v)
    db.commit()
    return {"id":org.id,"name":org.name,"industry":org.industry}

@app.post("/api/v1/orgs")
def create_org(payload: OrgIn, user=Depends(current_user), db: Session=Depends(get_db)):
    existing=db.query(models.Membership).filter(models.Membership.user_id==user.id).first()
    if existing:
        org=db.query(models.Organization).filter(models.Organization.id==existing.organization_id).first()
        for k,v in payload.model_dump().items(): setattr(org,k,v)
    else:
        org=models.Organization(**payload.model_dump())
        db.add(org);db.flush()
        db.add(models.Membership(user_id=user.id,organization_id=org.id,role="Owner"))
    db.commit()
    return {"id":org.id,"name":org.name,"industry":org.industry,"size":org.size}

@app.get("/api/v1/usage")
def usage(user=Depends(current_user), db:Session=Depends(get_db)):
    org=org_for(user,db)
    month=datetime.utcnow().strftime("%Y-%m")
    counter=db.query(models.UsageCounter).filter(models.UsageCounter.organization_id==org.id,models.UsageCounter.month==month).first()
    used=counter.assessments if counter else 0
    return {"used":used,"limit":3,"documents_limit":5,"month":month}

@app.post("/api/v1/documents/sample")
def load_sample_document(user=Depends(current_user), db: Session=Depends(get_db)):
    org=org_for(user,db)
    source=Path(__file__).resolve().parents[1]/"sample-policy.txt"
    content=source.read_bytes()
    import hashlib
    import uuid
    suffix=".txt"
    safe=f"{uuid.uuid4().hex}{suffix}"
    path=UPLOAD_DIR/safe
    path.write_bytes(content)
    text,pages=extract_text(str(path),"text/plain")
    doc=models.Document(
        organization_id=org.id,
        filename="Acme-sample-policy.txt",
        content_type="text/plain",
        file_path=str(path),
        text=text,
        file_hash=hashlib.sha256(content).hexdigest(),
    )
    db.add(doc);db.flush()
    chunks=chunk_text(pages)
    db.bulk_save_objects([
        models.DocumentChunk(
            organization_id=org.id,
            document_id=doc.id,
            text=chunk["text"],
            page=chunk["page"],
        )
        for chunk in chunks
    ])
    db.commit()
    return {"id":doc.id,"filename":doc.filename,"bytes":len(content),"chunks":len(chunks),"sample":True}

@app.post("/api/v1/documents/upload")
async def upload_document(file: UploadFile=File(...), user=Depends(current_user), db: Session=Depends(get_db)):
    org=org_for(user,db)
    count=db.query(models.Document).filter(models.Document.organization_id==org.id).count()
    if count >= 5: raise HTTPException(403,"Free plan allows 5 documents per assessment")
    suffix=Path(file.filename or "").suffix.lower()
    if suffix not in (".pdf",".docx",".txt",".doc"):
        raise HTTPException(400,"Unsupported file type")
    content=await file.read()
    if len(content)>MAX_SIZE: raise HTTPException(413,"Each file must be 10 MB or smaller")
    safe=f"{uuid.uuid4().hex}{suffix}"
    path=UPLOAD_DIR/safe
    path.write_bytes(content)
    text,pages=extract_text(str(path),file.content_type or "")
    import hashlib
    doc_hash=hashlib.sha256(content).hexdigest()
    doc=models.Document(organization_id=org.id,filename=Path(file.filename).name,content_type=file.content_type,file_path=str(path),text=text,file_hash=doc_hash)
    db.add(doc); db.flush()
    for chunk in chunk_text(pages):
        db.add(models.DocumentChunk(organization_id=org.id,document_id=doc.id,text=chunk["text"],page=chunk["page"]))
    db.commit()
    return {"id":doc.id,"filename":doc.filename,"bytes":len(content),"chunks":len(chunk_text(pages))}

@app.get("/api/v1/documents")
def documents(user=Depends(current_user),db:Session=Depends(get_db)):
    org=org_for(user,db)
    return [{"id":d.id,"filename":d.filename,"created_at":d.created_at.isoformat()} for d in db.query(models.Document).filter(models.Document.organization_id==org.id).all()]

@app.delete("/api/v1/documents/{doc_id}")
def delete_document(doc_id:int,user=Depends(current_user),db:Session=Depends(get_db)):
    org=org_for(user,db)
    doc=db.query(models.Document).filter(models.Document.id==doc_id,models.Document.organization_id==org.id).first()
    if not doc: raise HTTPException(404,"Document not found")
    db.query(models.DocumentChunk).filter(models.DocumentChunk.document_id==doc.id).delete()
    if doc.file_path and Path(doc.file_path).exists(): Path(doc.file_path).unlink()
    db.delete(doc);db.commit();return {"ok":True}

@app.get("/api/v1/controls")
def controls(framework: Optional[str]=None):
    names=framework and [framework] or ["ISO/IEC 27001:2022","DPDP Act 2023","CERT-In 2022","RBI Basics"]
    mapping={"ISO/IEC 27001:2022":"iso27001","DPDP Act 2023":"dpdp","CERT-In 2022":"cert-in","RBI Basics":"rbi"}
    result=[]
    for name in names:
        key=mapping[name]
        import json
        path=Path(__file__).resolve().parents[1]/"data"/"frameworks"/f"{key}.json"
        if path.exists(): result.append(json.loads(path.read_text()))
    return result

def run_analysis(assessment_id:int):
    db=SessionLocal()
    try:
        assessment=db.query(models.Assessment).filter(models.Assessment.id==assessment_id).first()
        if not assessment:return
        assessment.status="running";assessment.progress=5;db.commit()
        chunks=db.query(models.DocumentChunk).filter(models.DocumentChunk.organization_id==assessment.organization_id).all()
        document_ids={c.document_id for c in chunks if c.document_id}
        documents={d.id:d.filename for d in db.query(models.Document).filter(models.Document.id.in_(document_ids)).all()} if document_ids else {}
        chunk_dict=[{"text":c.text,"page":c.page,"filename":documents.get(c.document_id,"Sample")} for c in chunks]
        all_controls=[] 
        for fw in assessment.frameworks:
            all_controls += [(fw,c) for c in load_framework(fw)]
        total=max(len(all_controls),1)
        control_results=[]
        risk_items=[]
        tasks=[]
        for index,(fw,control) in enumerate(all_controls,1):
            retrieved=chunk_dict[:4]
            verdict=llm_verdict(control,retrieved) if os.getenv("GEMINI_API_KEY") or os.getenv("GROQ_API_KEY") else None
            if verdict is None:
                verdict=basic_verdict(control,chunk_dict)
            evidence=verdict["evidence_excerpt"]
            source=next((c["filename"] for c in chunk_dict if evidence and evidence[:80] in c["text"]), "Policy document") if chunk_dict else "No document"
            page=next((c["page"] for c in chunk_dict if evidence and evidence[:80] in c["text"]),None) if chunk_dict else None
            level=risk_level(verdict["likelihood"],verdict["impact"])
            control_results.append(models.ControlResult(
                assessment_id=assessment.id,
                organization_id=assessment.organization_id,
                framework=fw,
                control_id=control["id"],
                title=control["title"],
                theme=control["theme"],
                status=verdict["status"],
                confidence=verdict["confidence"],
                evidence_excerpt=evidence,
                source_file=source,
                page=page,
                likelihood=verdict["likelihood"],
                impact=verdict["impact"],
                risk_level=level,
                business_impact=verdict["business_impact"],
                remediation={"steps":verdict["remediation"],"owner":verdict["owner"],"effort":verdict["effort"]},
            ))
            if verdict["status"] in ("Gap","Partially Compliant"):
                risk_items.append(models.RiskItem(
                    organization_id=assessment.organization_id,
                    title=f"{control['id']}: {control['title']}",
                    owner=verdict["owner"],
                    due_date="",
                    status="Open",
                    likelihood=verdict["likelihood"],
                    impact=verdict["impact"],
                    risk_level=level,
                ))
                tasks.append(models.Task(
                    organization_id=assessment.organization_id,
                    title=f"Remediate {control['id']}: {control['title']}",
                    status="To Do",
                    owner=verdict["owner"],
                ))
            if index % 20 == 0:
                assessment.progress=int(index/total*95)
                db.commit()
        db.bulk_save_objects(control_results)
        db.bulk_save_objects(risk_items)
        db.bulk_save_objects(tasks)
        if control_results:
            passed=sum(1 for r in control_results if r.status=="Compliant")
            partial=sum(0.5 for r in control_results if r.status=="Partially Compliant")
            assessment.score=round((passed+partial)/len(control_results)*100,1)
        assessment.basic_mode=not(bool(os.getenv("GEMINI_API_KEY") or os.getenv("GROQ_API_KEY")))
        assessment.status="completed";assessment.progress=100;db.commit()
    finally:
        db.close()

@app.post("/api/v1/assessments")
@limiter.limit("30/minute")
def create_assessment(payload:AssessmentIn,background_tasks:BackgroundTasks,request:Request,user=Depends(current_user),db:Session=Depends(get_db)):
    org=org_for(user,db)
    month=datetime.utcnow().strftime("%Y-%m")
    counter=db.query(models.UsageCounter).filter(models.UsageCounter.organization_id==org.id,models.UsageCounter.month==month).first()
    used=counter.assessments if counter else 0
    if used>=3:raise HTTPException(403,"Monthly free-plan limit of 3 assessments reached")
    if not counter:
        counter=models.UsageCounter(organization_id=org.id,month=month,assessments=0);db.add(counter);db.flush()
    counter.assessments+=1
    assessment=models.Assessment(organization_id=org.id,name=payload.name,frameworks=payload.frameworks,status="queued")
    db.add(assessment);db.commit();db.refresh(assessment)
    background_tasks.add_task(run_analysis,assessment.id)
    return {"id":assessment.id,"status":"queued","progress":0}

@app.get("/api/v1/assessments")
def list_assessments(user=Depends(current_user),db:Session=Depends(get_db)):
    org=org_for(user,db)
    return [{"id":a.id,"name":a.name,"status":a.status,"progress":a.progress,"score":a.score,"basic_mode":a.basic_mode,"frameworks":a.frameworks,"created_at":a.created_at.isoformat()} for a in db.query(models.Assessment).filter(models.Assessment.organization_id==org.id).order_by(models.Assessment.created_at.desc()).all()]

@app.get("/api/v1/assessments/{assessment_id}/status")
def assessment_status(assessment_id:int,user=Depends(current_user),db:Session=Depends(get_db)):
    org=org_for(user,db)
    a=db.query(models.Assessment).filter(models.Assessment.id==assessment_id,models.Assessment.organization_id==org.id).first()
    if not a:raise HTTPException(404,"Assessment not found")
    return {"status":a.status,"progress":a.progress,"score":a.score,"basic_mode":a.basic_mode}

@app.get("/api/v1/assessments/{assessment_id}/results")
def assessment_results(assessment_id:int,user=Depends(current_user),db:Session=Depends(get_db)):
    org=org_for(user,db)
    a=db.query(models.Assessment).filter(models.Assessment.id==assessment_id,models.Assessment.organization_id==org.id).first()
    if not a:raise HTTPException(404,"Assessment not found")
    rows=db.query(models.ControlResult).filter(models.ControlResult.assessment_id==a.id,models.ControlResult.organization_id==org.id).all()
    return {"assessment":{"id":a.id,"name":a.name,"score":a.score,"basic_mode":a.basic_mode},"results":[{"id":r.id,"framework":r.framework,"control_id":r.control_id,"title":r.title,"theme":r.theme,"status":r.status,"confidence":r.confidence,"evidence_excerpt":r.evidence_excerpt,"source_file":r.source_file,"page":r.page,"likelihood":r.likelihood,"impact":r.impact,"risk_level":r.risk_level,"business_impact":r.business_impact,"remediation":r.remediation} for r in rows]}

@app.get("/api/v1/assessments/compare")
def compare(left:int,right:int,user=Depends(current_user),db:Session=Depends(get_db)):
    org=org_for(user,db)
    rows=db.query(models.Assessment).filter(models.Assessment.id.in_([left,right]),models.Assessment.organization_id==org.id).all()
    if len(rows)<2:raise HTTPException(404,"Both assessments are required")
    return [{"id":a.id,"name":a.name,"score":a.score,"created_at":a.created_at.isoformat()} for a in rows]

@app.get("/api/v1/risks")
def list_risks(user=Depends(current_user),db:Session=Depends(get_db)):
    org=org_for(user,db)
    return [{"id":r.id,"title":r.title,"owner":r.owner,"due_date":r.due_date,"status":r.status,"likelihood":r.likelihood,"impact":r.impact,"risk_level":r.risk_level} for r in db.query(models.RiskItem).filter(models.RiskItem.organization_id==org.id).all()]

@app.post("/api/v1/risks")
def create_risk(payload:RiskIn,user=Depends(current_user),db:Session=Depends(get_db)):
    org=org_for(user,db);r=models.RiskItem(organization_id=org.id,risk_level=risk_level(payload.likelihood,payload.impact),**payload.model_dump());db.add(r);db.commit();db.refresh(r);return {"id":r.id}

@app.put("/api/v1/risks/{risk_id}")
def update_risk(risk_id:int,payload:RiskIn,user=Depends(current_user),db:Session=Depends(get_db)):
    org=org_for(user,db);r=db.query(models.RiskItem).filter(models.RiskItem.id==risk_id,models.RiskItem.organization_id==org.id).first()
    if not r:raise HTTPException(404,"Risk not found")
    for k,v in payload.model_dump().items():setattr(r,k,v)
    r.risk_level=risk_level(r.likelihood,r.impact);db.commit();return {"ok":True}

@app.delete("/api/v1/risks/{risk_id}")
def delete_risk(risk_id:int,user=Depends(current_user),db:Session=Depends(get_db)):
    org=org_for(user,db)
    r=db.query(models.RiskItem).filter(models.RiskItem.id==risk_id,models.RiskItem.organization_id==org.id).first()
    if not r:raise HTTPException(404,"Risk not found")
    db.delete(r);db.commit();return {"ok":True}

@app.get("/api/v1/risks/export")
def export_risks(user=Depends(current_user),db:Session=Depends(get_db)):
    org=org_for(user,db)
    rows=db.query(models.RiskItem).filter(models.RiskItem.organization_id==org.id).all()
    bio=io.StringIO();writer=csv.writer(bio)
    writer.writerow(["Title","Owner","Due date","Status","Likelihood","Impact","Risk"])
    for r in rows:
        writer.writerow([r.title,r.owner,r.due_date,r.status,r.likelihood,r.impact,r.risk_level])
    bio.seek(0)
    return StreamingResponse(iter([bio.getvalue()]),media_type="text/csv",headers={"Content-Disposition":"attachment; filename=\"compliance-risk-register.csv\""})

@app.get("/api/v1/tasks")
def list_tasks(user=Depends(current_user),db:Session=Depends(get_db)):
    org=org_for(user,db);return [{"id":t.id,"title":t.title,"status":t.status,"owner":t.owner} for t in db.query(models.Task).filter(models.Task.organization_id==org.id).all()]

@app.post("/api/v1/tasks")
def create_task(payload:TaskIn,user=Depends(current_user),db:Session=Depends(get_db)):
    org=org_for(user,db);t=models.Task(organization_id=org.id,**payload.model_dump());db.add(t);db.commit();db.refresh(t);return {"id":t.id}

@app.put("/api/v1/tasks/{task_id}")
def update_task(task_id:int,payload:TaskIn,user=Depends(current_user),db:Session=Depends(get_db)):
    org=org_for(user,db);t=db.query(models.Task).filter(models.Task.id==task_id,models.Task.organization_id==org.id).first()
    if not t:raise HTTPException(404,"Task not found")
    t.title=payload.title;t.status=payload.status;t.owner=payload.owner;db.commit();return {"ok":True}

@app.delete("/api/v1/tasks/{task_id}")
def delete_task(task_id:int,user=Depends(current_user),db:Session=Depends(get_db)):
    org=org_for(user,db)
    t=db.query(models.Task).filter(models.Task.id==task_id,models.Task.organization_id==org.id).first()
    if not t:raise HTTPException(404,"Task not found")
    db.delete(t);db.commit();return {"ok":True}

@app.post("/api/v1/policies/generate")
def generate_policy(payload:PolicyIn,user=Depends(current_user),db:Session=Depends(get_db)):
    org=org_for(user,db)
    content=f"""Purpose\nThis policy establishes ComplyIndia's approach to {payload.title.lower()}.\n\nScope\nIt applies to {org.name}, its personnel, systems and relevant third parties in the {org.industry} industry.\n\nRules\nResponsibilities and control requirements must be implemented, documented and retained for evidence. Exceptions require written approval and are reviewed regularly.\n\nResponsibilities\n- Leadership: provide resources and oversight\n- Control owner: operate and evidence the requirement\n- Staff: follow procedures and report events\n\nReview cycle\nReview at least annually and after significant operational or regulatory change."""
    policy=models.GeneratedPolicy(organization_id=org.id,title=payload.title,content=content);db.add(policy);db.commit();db.refresh(policy)
    return {"id":policy.id,"title":policy.title,"content":policy.content}

@app.get("/api/v1/policies")
def policies(user=Depends(current_user),db:Session=Depends(get_db)):
    org=org_for(user,db);return [{"id":p.id,"title":p.title,"content":p.content} for p in db.query(models.GeneratedPolicy).filter(models.GeneratedPolicy.organization_id==org.id).all()]

@app.post("/api/v1/policies/{policy_id}/save")
def save_policy(policy_id:int,payload:PolicyIn,user=Depends(current_user),db:Session=Depends(get_db)):
    org=org_for(user,db);p=db.query(models.GeneratedPolicy).filter(models.GeneratedPolicy.id==policy_id,models.GeneratedPolicy.organization_id==org.id).first()
    if not p:raise HTTPException(404,"Policy not found")
    p.title=payload.title;p.content=payload.content;db.commit();return {"ok":True}

@app.get("/api/v1/policies/{policy_id}/docx")
def policy_docx(policy_id:int,user=Depends(current_user),db:Session=Depends(get_db)):
    org=org_for(user,db);p=db.query(models.GeneratedPolicy).filter(models.GeneratedPolicy.id==policy_id,models.GeneratedPolicy.organization_id==org.id).first()
    if not p:raise HTTPException(404,"Policy not found")
    doc=WordDocument();doc.add_heading(p.title,0)
    for line in p.content.split("\n"): doc.add_paragraph(line)
    bio=io.BytesIO();doc.save(bio);bio.seek(0)
    return StreamingResponse(bio,media_type="application/vnd.openxmlformats-officedocument.wordprocessingml.document",headers={"Content-Disposition":f'attachment; filename="{p.title[:40]}.docx"'})

@app.post("/api/v1/chat/ask")
def chat(payload:ChatIn,user=Depends(current_user),db:Session=Depends(get_db)):
    org=org_for(user,db)
    a=db.query(models.Assessment).filter(models.Assessment.id==payload.assessment_id,models.Assessment.organization_id==org.id).first()
    if not a:raise HTTPException(404,"Assessment not found")
    results=db.query(models.ControlResult).filter(models.ControlResult.assessment_id==a.id).all()
    relevant=[r for r in results if payload.question.lower() in (r.control_id+" "+r.title).lower() or r.control_id.lower() in payload.question.lower()]
    if relevant:
        r=relevant[0];answer=f"{r.control_id} is marked {r.status}. The plain-language requirement is: {r.title}. " + (f"Evidence found: {r.evidence_excerpt[:180]}" if r.evidence_excerpt else "No supporting evidence was found in the uploaded documents.")
        sources=[{"control":r.control_id,"file":r.source_file,"page":r.page}]
    else:
        answer="I found this question relevant to your assessment, but no exact control match. Review the framework control list and uploaded evidence before drawing a conclusion."
        sources=[]
    db.add(models.ChatMessage(organization_id=org.id,assessment_id=a.id,role="assistant",content=answer,sources=sources));db.commit()
    return {"answer":answer,"sources":sources}

@app.get("/api/v1/chat/{assessment_id}")
def chat_history(assessment_id:int,user=Depends(current_user),db:Session=Depends(get_db)):
    org=org_for(user,db)
    a=db.query(models.Assessment).filter(models.Assessment.id==assessment_id,models.Assessment.organization_id==org.id).first()
    if not a:raise HTTPException(404,"Assessment not found")
    messages=db.query(models.ChatMessage).filter(models.ChatMessage.assessment_id==a.id,models.ChatMessage.organization_id==org.id).all()
    return [{"id":m.id,"role":m.role,"content":m.content,"sources":m.sources} for m in messages]

@app.get("/api/v1/reports/{assessment_id}/{format}")
def report(assessment_id:int,format:str,user=Depends(current_user),db:Session=Depends(get_db)):
    org=org_for(user,db);a=db.query(models.Assessment).filter(models.Assessment.id==assessment_id,models.Assessment.organization_id==org.id).first()
    if not a:raise HTTPException(404,"Assessment not found")
    rows=db.query(models.ControlResult).filter(models.ControlResult.assessment_id==a.id).all()
    if format=="csv":
        bio=io.StringIO();writer=csv.writer(bio);writer.writerow(["Framework","Control","Title","Status","Confidence","Risk","Evidence","File","Page","Remediation"])
        for r in rows:writer.writerow([r.framework,r.control_id,r.title,r.status,r.confidence,r.risk_level,r.evidence_excerpt,r.source_file,r.page,json.dumps(r.remediation)])
        bio.seek(0);return StreamingResponse(iter([bio.getvalue()]),media_type="text/csv",headers={"Content-Disposition":f'attachment; filename="complyindia-assessment-{a.id}.csv"'})
    if format=="json":
        data={"assessment":a.name,"score":a.score,"disclaimer":"Automated guidance, not legal advice. Verify against the official text.","results":[{"framework":r.framework,"control":r.control_id,"status":r.status,"evidence":r.evidence_excerpt,"risk":r.risk_level,"remediation":r.remediation} for r in rows]}
        return Response(content=json.dumps(data,indent=2),media_type="application/json",headers={"Content-Disposition":f'attachment; filename="complyindia-assessment-{a.id}.json"'})
    if format=="pdf":
        bio=io.BytesIO();doc=SimpleDocTemplate(bio,pagesize=A4);styles=getSampleStyleSheet();story=[Paragraph("ComplyIndia Assessment Report",styles["Title"]),Spacer(1,12),Paragraph(f"<b>{a.name}</b>",styles["Heading2"]),Paragraph(f"Overall score: {a.score:.1f}%",styles["Normal"]),Spacer(1,12)]
        story += [Paragraph("Executive summary",styles["Heading2"]),Paragraph(f"{len(rows)} controls assessed across {len(a.frameworks)} framework(s).",styles["Normal"]),Spacer(1,12)]
        for r in rows:
            story += [Paragraph(f"{r.control_id} — {r.title}",styles["Heading3"]),Paragraph(f"Status: {r.status} | Risk: {r.risk_level}",styles["Normal"]),Paragraph(f"Evidence: {r.evidence_excerpt or 'No supporting evidence found.'}",styles["Normal"]),Paragraph(f"Source: {r.source_file or 'Not available'}" + (f", page {r.page}" if r.page else ""),styles["Normal"]),Spacer(1,6)]
        story += [Spacer(1,12),Paragraph("<b>Automated guidance, not legal advice. Verify against the official text.</b>",styles["Normal"])]
        doc.build(story);bio.seek(0);return StreamingResponse(bio,media_type="application/pdf",headers={"Content-Disposition":f'attachment; filename="complyindia-assessment-{a.id}.pdf"'})
    raise HTTPException(400,"Use pdf, csv or json")

@app.delete("/api/v1/settings/data")
def delete_data(user=Depends(current_user),db:Session=Depends(get_db)):
    org=org_for(user,db)
    for doc in db.query(models.Document).filter(models.Document.organization_id==org.id).all():
        if doc.file_path and Path(doc.file_path).exists():Path(doc.file_path).unlink()
    for cls in (models.DocumentChunk,models.ControlResult,models.Document,models.RiskItem,models.Task,models.GeneratedPolicy,models.ChatMessage,models.Assessment,models.UsageCounter):
        db.query(cls).filter(cls.organization_id==org.id).delete(synchronize_session=False)
    db.commit();return {"ok":True}
