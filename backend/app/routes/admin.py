from datetime import date
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session
from app.database import get_db
from app.models import Admin, Worker, Contractor, Job, Notification
from app.schemas import AdminStats, ContractorOut, JobOut, TokenResponse, WorkerOut
from app.core.auth import get_current_admin, verify_password, create_token, hash_password
from pydantic import BaseModel

router = APIRouter(prefix="/admin", tags=["admin"])


class AdminLogin(BaseModel):
    phone: str
    password: str


@router.post("/login", response_model=TokenResponse)
def admin_login(body: AdminLogin, db: Session = Depends(get_db)):
    admin = db.query(Admin).filter(Admin.phone == body.phone).first()
    if not admin or not verify_password(body.password, admin.password_hash):
        raise HTTPException(status_code=401, detail="Invalid credentials")
    token = create_token({"sub": str(admin.admin_id), "role": "admin"})
    return {"access_token": token, "token_type": "bearer", "contractor": None}


@router.get("/stats", response_model=AdminStats)
def admin_stats(db: Session = Depends(get_db), admin: Admin = Depends(get_current_admin)):
    today = date.today()
    return AdminStats(
        total_workers=db.query(Worker).filter(Worker.is_active == True).count(),
        total_contractors=db.query(Contractor).filter(Contractor.is_active == True).count(),
        total_jobs=db.query(Job).filter(Job.job_type == 'contractor').count(),
        total_individual_jobs=db.query(Job).filter(Job.job_type == 'individual').count(),
        jobs_today=db.query(Job).filter(Job.job_date == today).count(),
        workers_available=db.query(Worker).filter(Worker.is_available == True, Worker.is_active == True).count(),
    )


@router.get("/workers")
def list_workers(db: Session = Depends(get_db), admin: Admin = Depends(get_current_admin)):
    workers = db.query(Worker).order_by(Worker.created_at.desc()).all()
    return [WorkerOut.model_validate(w) for w in workers]


@router.get("/contractors")
def list_contractors(db: Session = Depends(get_db), admin: Admin = Depends(get_current_admin)):
    contractors = db.query(Contractor).all()
    return [ContractorOut.model_validate(c) for c in contractors]


@router.get("/jobs")
def list_all_jobs(db: Session = Depends(get_db), admin: Admin = Depends(get_current_admin)):
    jobs = db.query(Job).order_by(Job.created_at.desc()).limit(100).all()
    result = []
    for j in jobs:
        out = JobOut.model_validate(j)
        out.fill_percentage = (
            round((j.confirmed_count / j.required_count) * 100, 1)
            if j.required_count > 0 else 0.0
        )
        result.append(out)
    return result


@router.post("/contractors/{contractor_id}/deactivate")
def deactivate_contractor(contractor_id: str, db: Session = Depends(get_db), admin: Admin = Depends(get_current_admin)):
    c = db.query(Contractor).filter(Contractor.contractor_id == contractor_id).first()
    if not c:
        raise HTTPException(status_code=404, detail="Contractor not found")
    c.is_active = False
    db.commit()
    return {"message": "Contractor deactivated"}


@router.post("/workers/{worker_id}/deactivate")
def deactivate_worker(worker_id: str, db: Session = Depends(get_db), admin: Admin = Depends(get_current_admin)):
    w = db.query(Worker).filter(Worker.worker_id == worker_id).first()
    if not w:
        raise HTTPException(status_code=404, detail="Worker not found")
    w.is_active = False
    db.commit()
    return {"message": "Worker deactivated"}


class CompanyCreate(BaseModel):
    name: str


@router.get("/companies")
def list_companies(db: Session = Depends(get_db), admin: Admin = Depends(get_current_admin)):
    from app.models import Company
    return [
        {"company_id": str(c.company_id), "name": c.name, "owner_contractor_id": str(c.owner_contractor_id)}
        for c in db.query(Company).all()
    ]


@router.post("/contractors/{contractor_id}/company")
def make_company(contractor_id: str, body: CompanyCreate, db: Session = Depends(get_db),
                 admin: Admin = Depends(get_current_admin)):
    """Turns a contractor login into a company account (plans shifts, scans attendance)."""
    from app.models import Company
    c = db.query(Contractor).filter(Contractor.contractor_id == contractor_id).first()
    if not c:
        raise HTTPException(status_code=404, detail="Contractor not found")
    company = db.query(Company).filter(Company.owner_contractor_id == c.contractor_id).first()
    if company:
        company.name = body.name.strip()
    else:
        company = Company(owner_contractor_id=c.contractor_id, name=body.name.strip())
        db.add(company)
    db.commit()
    return {"company_id": str(company.company_id), "name": company.name}
