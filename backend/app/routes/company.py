"""
Company shift staffing + QR gate attendance.

Flow: a company (e.g. a dairy plant) plans tomorrow's shifts and allocates headcount to
its labour contractors. Each allocation is backed by a normal Job owned by the contractor,
who fills it from their own crew (accepted Applications). At the gate the company's
supervisor scans each worker's signed QR to check them in / out.
"""
import csv
import io
import logging
from datetime import date, datetime, time, timedelta, timezone
from typing import List, Optional

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Query
from fastapi.responses import HTMLResponse, Response
from pydantic import BaseModel, field_validator
from sqlalchemy.orm import Session

from app.config import settings
from app.core.auth import _decode_token, create_token, get_current_worker, get_mobile_contractor
from app.core.qr import parse_worker_qr, worker_qr_data_uri, worker_qr_png
from app.database import get_db
from app.models import (
    Application, ApplicationStatus, Attendance, Company, CompanyContractor, Contractor,
    ContractorWorker, DeviceToken, Job, JobStatus, ShiftAllocation, ShiftDemand, SkillEnum, Worker,
)
from app.schemas import _normalize_phone

router = APIRouter(prefix="/mobile", tags=["company"])
logger = logging.getLogger(__name__)

IST = timezone(timedelta(hours=5, minutes=30))
DOUBLE_SCAN_GUARD = timedelta(minutes=5)   # a 2nd scan this soon is a duplicate, not a check-out
MAX_SHIFT_LENGTH = timedelta(hours=20)     # an open check-in older than this is abandoned


def _now_utc() -> datetime:
    return datetime.utcnow()


def _today_ist() -> date:
    return datetime.now(IST).date()


def _ist(dt: Optional[datetime]) -> Optional[str]:
    """Naive-UTC DB datetime → ISO string in IST (so the app shows local time correctly)."""
    if not dt:
        return None
    return dt.replace(tzinfo=timezone.utc).astimezone(IST).isoformat(timespec="minutes")


def _hours(a: Attendance) -> Optional[float]:
    if not a.check_out_at:
        return None
    return round((a.check_out_at - a.check_in_at).total_seconds() / 3600, 2)


def _parse_time(v):
    if isinstance(v, str) and v.count(":") == 1:
        return v + ":00"
    return v


# ── Notifications (push + WhatsApp, both best-effort) ─────────────────────────

async def _notify_phones(phones: List[str], title: str, body: str) -> None:
    from app.database import SessionLocal
    from app.services.bot_service import _send_expo_push
    from app.services.whatsapp_service import whatsapp_service

    db = SessionLocal()
    try:
        tokens = [t.token for t in db.query(DeviceToken).filter(DeviceToken.phone.in_(phones)).all()]
    finally:
        db.close()
    if tokens:
        try:
            await _send_expo_push(tokens, title, body)
        except Exception as e:
            logger.error("Push failed: %s", e)
    for phone in phones:
        try:
            await whatsapp_service.send_text(phone, f"*{title}*\n\n{body}")
        except Exception as e:
            logger.error("WhatsApp to %s failed: %s", phone, e)


def _shift_label(d: ShiftDemand) -> str:
    return (f"{d.shift_name} · {d.shift_date.strftime('%a %d %b')} · "
            f"{d.start_time.strftime('%I:%M %p')}–{d.end_time.strftime('%I:%M %p')}")


# ── Auth helpers ──────────────────────────────────────────────────────────────

def get_company(
    db: Session = Depends(get_db),
    contractor: Contractor = Depends(get_mobile_contractor),
) -> Company:
    company = db.query(Company).filter(Company.owner_contractor_id == contractor.contractor_id).first()
    if not company:
        raise HTTPException(status_code=404, detail="Not a company account")
    return company


def _link_token(sub: str, role: str) -> str:
    return create_token({"sub": sub, "role": role}, timedelta(minutes=15))


def _check_link_token(token: str, role: str) -> str:
    payload = _decode_token(token)
    if payload.get("role") != role or not payload.get("sub"):
        raise HTTPException(status_code=401, detail="Invalid link")
    return payload["sub"]


def _public_base() -> str:
    return settings.PUBLIC_API_URL.rstrip("/")


# ── Schemas ───────────────────────────────────────────────────────────────────

class ContractorLink(BaseModel):
    phone: str

    @field_validator("phone")
    @classmethod
    def v_phone(cls, v):
        return _normalize_phone(v)


class AllocationIn(BaseModel):
    contractor_id: str
    count: int


class ShiftCreate(BaseModel):
    shift_date: date
    shift_name: str
    start_time: time
    end_time: time
    skill: SkillEnum = SkillEnum.helper
    required_count: int
    rate: int = 0
    location: str
    notes: Optional[str] = None
    allocations: List[AllocationIn] = []

    @field_validator("start_time", "end_time", mode="before")
    @classmethod
    def v_time(cls, v):
        return _parse_time(v)


class ShiftCopy(BaseModel):
    from_date: date
    to_date: date


class ScanIn(BaseModel):
    qr: Optional[str] = None
    phone: Optional[str] = None


class RosterAdd(BaseModel):
    name: str
    phone: str
    skill: SkillEnum = SkillEnum.helper

    @field_validator("phone")
    @classmethod
    def v_phone(cls, v):
        return _normalize_phone(v)


class AssignIn(BaseModel):
    worker_ids: List[str]


# ══ Company: profile + contractors ═══════════════════════════════════════════

@router.get("/company/me")
def company_me(company: Company = Depends(get_company)):
    return {"company_id": str(company.company_id), "name": company.name}


def _contractor_out(c: Contractor) -> dict:
    return {"contractor_id": str(c.contractor_id), "name": c.name, "phone": c.phone,
            "company_name": c.company_name, "city": c.city}


@router.get("/company/contractors")
def company_contractors(db: Session = Depends(get_db), company: Company = Depends(get_company)):
    links = db.query(CompanyContractor).filter(CompanyContractor.company_id == company.company_id).all()
    return [_contractor_out(l.contractor) for l in links]


@router.post("/company/contractors", status_code=201)
async def link_contractor(
    body: ContractorLink,
    background_tasks: BackgroundTasks,
    db: Session = Depends(get_db),
    company: Company = Depends(get_company),
):
    c = db.query(Contractor).filter(Contractor.phone == body.phone, Contractor.is_active == True).first()  # noqa: E712
    if not c:
        raise HTTPException(status_code=404, detail="No contractor with this phone on Chowk. Ask them to install Chowk and register as a contractor.")
    if c.contractor_id == company.owner_contractor_id:
        raise HTTPException(status_code=400, detail="That is your own account")
    exists = db.query(CompanyContractor).filter_by(company_id=company.company_id, contractor_id=c.contractor_id).first()
    if not exists:
        db.add(CompanyContractor(company_id=company.company_id, contractor_id=c.contractor_id))
        db.commit()
        background_tasks.add_task(
            _notify_phones, [c.phone], "Chowk: new company partner",
            f"{company.name} added you as a labour contractor. Their shift requests will appear in your Chowk jobs.",
        )
    return _contractor_out(c)


@router.delete("/company/contractors/{contractor_id}")
def unlink_contractor(contractor_id: str, db: Session = Depends(get_db), company: Company = Depends(get_company)):
    db.query(CompanyContractor).filter_by(company_id=company.company_id, contractor_id=contractor_id).delete()
    db.commit()
    return {"message": "Removed"}


# ══ Company: shift planning ══════════════════════════════════════════════════

def _accepted_count(db: Session, job_id) -> int:
    return db.query(Application).filter(
        Application.job_id == job_id, Application.status == ApplicationStatus.accepted
    ).count()


def _sync_job_fill(db: Session, job: Job) -> None:
    job.confirmed_count = _accepted_count(db, job.job_id)
    if job.status in (JobStatus.open, JobStatus.filled):
        job.status = JobStatus.filled if job.confirmed_count >= job.required_count else JobStatus.open


def _job_for_allocation(company: Company, demand: ShiftDemand, contractor: Contractor, count: int) -> Job:
    owner = company.owner
    return Job(
        contractor_id=contractor.contractor_id,
        title=f"{company.name} — {demand.shift_name}",
        skill=demand.skill,
        required_count=count,
        job_date=demand.shift_date,
        rate=demand.rate,
        location=demand.location,
        city=owner.city if owner else contractor.city,
        start_time=demand.start_time,
        description=(f"{company.name} shift {demand.shift_name}: "
                     f"{demand.start_time.strftime('%I:%M %p')}–{demand.end_time.strftime('%I:%M %p')}. "
                     f"Assign workers from your crew." + (f"\n{demand.notes}" if demand.notes else "")),
        expires_at=datetime.combine(demand.shift_date, time(23, 59, 59)),
    )


def _apply_allocations(db: Session, company: Company, demand: ShiftDemand,
                       allocations: List[AllocationIn]) -> List[str]:
    """Upserts allocations; returns phones of contractors to notify."""
    linked = {str(l.contractor_id) for l in
              db.query(CompanyContractor).filter(CompanyContractor.company_id == company.company_id).all()}
    existing = {str(a.contractor_id): a for a in demand.allocations}
    notify = []
    for a in allocations:
        if a.contractor_id not in linked:
            raise HTTPException(status_code=400, detail="Contractor is not linked to your company")
        if a.count < 0:
            raise HTTPException(status_code=400, detail="Count cannot be negative")
        alloc = existing.get(a.contractor_id)
        if alloc:
            if alloc.count == a.count:
                continue
            alloc.count = a.count
            alloc.job.required_count = a.count
            if a.count == 0:
                alloc.job.status = JobStatus.cancelled
            else:
                if alloc.job.status == JobStatus.cancelled:
                    alloc.job.status = JobStatus.open
                _sync_job_fill(db, alloc.job)
            notify.append(alloc.contractor.phone)
        elif a.count > 0:
            contractor = db.query(Contractor).filter(Contractor.contractor_id == a.contractor_id).first()
            job = _job_for_allocation(company, demand, contractor, a.count)
            db.add(job)
            db.flush()
            db.add(ShiftAllocation(demand_id=demand.demand_id, contractor_id=contractor.contractor_id,
                                   job_id=job.job_id, count=a.count))
            notify.append(contractor.phone)
    return notify


def _demand_summary(db: Session, d: ShiftDemand) -> dict:
    present_by_contractor = {}
    checked_out = 0
    for a in db.query(Attendance).filter(Attendance.demand_id == d.demand_id).all():
        key = str(a.contractor_id) if a.contractor_id else None
        present_by_contractor[key] = present_by_contractor.get(key, 0) + 1
        checked_out += 1 if a.check_out_at else 0
    allocations = []
    for a in d.allocations:
        allocations.append({
            "allocation_id": str(a.allocation_id),
            "contractor_id": str(a.contractor_id),
            "contractor_name": a.contractor.name,
            "contractor_phone": a.contractor.phone,
            "job_id": str(a.job_id),
            "count": a.count,
            "assigned": _accepted_count(db, a.job_id),
            "present": present_by_contractor.get(str(a.contractor_id), 0),
        })
    return {
        "demand_id": str(d.demand_id),
        "shift_date": d.shift_date.isoformat(),
        "shift_name": d.shift_name,
        "start_time": d.start_time.strftime("%H:%M"),
        "end_time": d.end_time.strftime("%H:%M"),
        "skill": d.skill.value,
        "required_count": d.required_count,
        "rate": d.rate,
        "location": d.location,
        "notes": d.notes,
        "status": d.status,
        "allocations": allocations,
        "allocated": sum(a["count"] for a in allocations),
        "assigned": sum(a["assigned"] for a in allocations),
        "present": sum(present_by_contractor.values()),
        "checked_out": checked_out,
    }


@router.post("/company/shifts", status_code=201)
async def create_shift(
    body: ShiftCreate,
    background_tasks: BackgroundTasks,
    db: Session = Depends(get_db),
    company: Company = Depends(get_company),
):
    if body.required_count <= 0:
        raise HTTPException(status_code=400, detail="Required count must be at least 1")
    demand = ShiftDemand(
        company_id=company.company_id, shift_date=body.shift_date, shift_name=body.shift_name.strip(),
        start_time=body.start_time, end_time=body.end_time, skill=body.skill,
        required_count=body.required_count, rate=body.rate, location=body.location.strip(), notes=body.notes,
    )
    db.add(demand)
    db.flush()
    phones = _apply_allocations(db, company, demand, body.allocations)
    db.commit()
    db.refresh(demand)
    if phones:
        background_tasks.add_task(_notify_phones, phones, f"New shift request: {company.name}",
                                  f"{_shift_label(demand)}\nOpen Chowk to assign your workers.")
    return _demand_summary(db, demand)


@router.put("/company/shifts/{demand_id}/allocations")
async def update_allocations(
    demand_id: str,
    body: List[AllocationIn],
    background_tasks: BackgroundTasks,
    db: Session = Depends(get_db),
    company: Company = Depends(get_company),
):
    demand = db.query(ShiftDemand).filter_by(demand_id=demand_id, company_id=company.company_id).first()
    if not demand or demand.status != "open":
        raise HTTPException(status_code=404, detail="Shift not found")
    phones = _apply_allocations(db, company, demand, body)
    db.commit()
    db.refresh(demand)
    if phones:
        background_tasks.add_task(_notify_phones, phones, f"Shift updated: {company.name}",
                                  f"{_shift_label(demand)}\nYour headcount changed — check Chowk.")
    return _demand_summary(db, demand)


@router.post("/company/shifts/{demand_id}/cancel")
async def cancel_shift(
    demand_id: str,
    background_tasks: BackgroundTasks,
    db: Session = Depends(get_db),
    company: Company = Depends(get_company),
):
    demand = db.query(ShiftDemand).filter_by(demand_id=demand_id, company_id=company.company_id).first()
    if not demand:
        raise HTTPException(status_code=404, detail="Shift not found")
    demand.status = "cancelled"
    phones = []
    for a in demand.allocations:
        a.job.status = JobStatus.cancelled
        phones.append(a.contractor.phone)
        phones += [app.worker.phone for app in a.job.applications if app.status == ApplicationStatus.accepted]
    db.commit()
    if phones:
        background_tasks.add_task(_notify_phones, list(set(phones)), f"Shift cancelled: {company.name}",
                                  f"{_shift_label(demand)} has been cancelled.")
    return {"message": "Shift cancelled"}


@router.post("/company/shifts/copy")
async def copy_shifts(
    body: ShiftCopy,
    background_tasks: BackgroundTasks,
    db: Session = Depends(get_db),
    company: Company = Depends(get_company),
):
    """Repeat a day's plan (same shifts + contractor split) on another date."""
    src = db.query(ShiftDemand).filter_by(company_id=company.company_id, shift_date=body.from_date, status="open").all()
    if not src:
        raise HTTPException(status_code=404, detail="No shifts on that date to copy")
    if db.query(ShiftDemand).filter_by(company_id=company.company_id, shift_date=body.to_date, status="open").count():
        raise HTTPException(status_code=409, detail="Shifts already planned for that date")
    created, phones = [], []
    for s in src:
        d = ShiftDemand(company_id=company.company_id, shift_date=body.to_date, shift_name=s.shift_name,
                        start_time=s.start_time, end_time=s.end_time, skill=s.skill,
                        required_count=s.required_count, rate=s.rate, location=s.location, notes=s.notes)
        db.add(d)
        db.flush()
        phones += _apply_allocations(db, company, d, [
            AllocationIn(contractor_id=str(a.contractor_id), count=a.count) for a in s.allocations if a.count > 0
        ])
        created.append(d)
    db.commit()
    if phones:
        background_tasks.add_task(_notify_phones, list(set(phones)), f"New shift requests: {company.name}",
                                  f"Shifts for {body.to_date.strftime('%a %d %b')} are planned. Open Chowk to assign workers.")
    return [_demand_summary(db, d) for d in created]


@router.get("/company/dashboard")
def company_dashboard(
    day: Optional[date] = Query(None, alias="date"),
    db: Session = Depends(get_db),
    company: Company = Depends(get_company),
):
    day = day or _today_ist()
    demands = (db.query(ShiftDemand)
               .filter_by(company_id=company.company_id, shift_date=day)
               .order_by(ShiftDemand.start_time).all())
    shifts = [_demand_summary(db, d) for d in demands]
    open_shifts = [s for s in shifts if s["status"] == "open"]
    unrostered = db.query(Attendance).filter(
        Attendance.company_id == company.company_id, Attendance.shift_date == day,
        Attendance.demand_id.is_(None)).count()
    return {
        "date": day.isoformat(),
        "company": company.name,
        "shifts": shifts,
        "totals": {
            "required": sum(s["required_count"] for s in open_shifts),
            "allocated": sum(s["allocated"] for s in open_shifts),
            "assigned": sum(s["assigned"] for s in open_shifts),
            "present": sum(s["present"] for s in open_shifts) + unrostered,
            "unrostered": unrostered,
        },
    }


# ══ Company: gate attendance ═════════════════════════════════════════════════

def _attendance_out(a: Attendance) -> dict:
    return {
        "attendance_id": str(a.attendance_id),
        "worker_id": str(a.worker_id),
        "worker_name": a.worker.name,
        "worker_phone": a.worker.phone,
        "contractor_name": a.contractor.name if a.contractor else None,
        "shift_name": a.demand.shift_name if a.demand else None,
        "shift_date": a.shift_date.isoformat(),
        "check_in_at": _ist(a.check_in_at),
        "check_out_at": _ist(a.check_out_at),
        "hours": _hours(a),
        "rostered": a.demand_id is not None,
    }


def _find_roster_slot(db: Session, company: Company, worker: Worker, now: datetime):
    """The company shift (today IST) this worker was assigned to whose start is closest to now."""
    today = _today_ist()
    rows = (db.query(ShiftDemand, ShiftAllocation)
            .join(ShiftAllocation, ShiftAllocation.demand_id == ShiftDemand.demand_id)
            .join(Application, Application.job_id == ShiftAllocation.job_id)
            .filter(ShiftDemand.company_id == company.company_id,
                    ShiftDemand.shift_date == today,
                    ShiftDemand.status == "open",
                    Application.worker_id == worker.worker_id,
                    Application.status == ApplicationStatus.accepted)
            .all())
    if not rows:
        return None, None
    now_ist = now.replace(tzinfo=timezone.utc).astimezone(IST)
    now_min = now_ist.hour * 60 + now_ist.minute
    return min(rows, key=lambda r: abs(r[0].start_time.hour * 60 + r[0].start_time.minute - now_min))


@router.post("/company/attendance/scan")
def scan_attendance(body: ScanIn, db: Session = Depends(get_db), company: Company = Depends(get_company)):
    worker = None
    if body.qr:
        worker_id = parse_worker_qr(body.qr)
        if not worker_id:
            raise HTTPException(status_code=400, detail="Not a valid Chowk worker QR")
        worker = db.query(Worker).filter(Worker.worker_id == worker_id).first()
    elif body.phone:
        worker = db.query(Worker).filter(Worker.phone == _normalize_phone(body.phone)).first()
    if not worker:
        raise HTTPException(status_code=404, detail="Worker not found")

    now = _now_utc()
    open_row = (db.query(Attendance)
                .filter(Attendance.company_id == company.company_id,
                        Attendance.worker_id == worker.worker_id,
                        Attendance.check_out_at.is_(None),
                        Attendance.check_in_at >= now - MAX_SHIFT_LENGTH)
                .order_by(Attendance.check_in_at.desc()).first())

    if open_row:
        if now - open_row.check_in_at < DOUBLE_SCAN_GUARD:
            return {"action": "duplicate", **_attendance_out(open_row)}
        open_row.check_out_at = now
        db.commit()
        return {"action": "check_out", **_attendance_out(open_row)}

    demand, allocation = _find_roster_slot(db, company, worker, now)
    row = Attendance(
        company_id=company.company_id, worker_id=worker.worker_id,
        demand_id=demand.demand_id if demand else None,
        contractor_id=allocation.contractor_id if allocation else None,
        shift_date=demand.shift_date if demand else _today_ist(),
        check_in_at=now,
    )
    if not allocation:
        # Not on today's roster — still record, attributed to their contractor if we know one.
        link = (db.query(ContractorWorker)
                .join(CompanyContractor, CompanyContractor.contractor_id == ContractorWorker.contractor_id)
                .filter(CompanyContractor.company_id == company.company_id,
                        ContractorWorker.worker_id == worker.worker_id).first())
        row.contractor_id = link.contractor_id if link else None
    db.add(row)
    db.commit()
    db.refresh(row)
    return {"action": "check_in", **_attendance_out(row)}


@router.get("/company/attendance")
def list_attendance(
    day: Optional[date] = Query(None, alias="date"),
    db: Session = Depends(get_db),
    company: Company = Depends(get_company),
):
    day = day or _today_ist()
    rows = (db.query(Attendance)
            .filter(Attendance.company_id == company.company_id, Attendance.shift_date == day)
            .order_by(Attendance.check_in_at.desc()).all())
    return [_attendance_out(a) for a in rows]


def _report_rows(db: Session, company: Company, start: date, end: date) -> List[Attendance]:
    return (db.query(Attendance)
            .filter(Attendance.company_id == company.company_id,
                    Attendance.shift_date >= start, Attendance.shift_date <= end)
            .order_by(Attendance.shift_date, Attendance.check_in_at).all())


@router.get("/company/report")
def attendance_report(
    start: date = Query(...),
    end: date = Query(...),
    db: Session = Depends(get_db),
    company: Company = Depends(get_company),
):
    by_contractor: dict = {}
    for a in _report_rows(db, company, start, end):
        key = a.contractor.name if a.contractor else "Unassigned"
        r = by_contractor.setdefault(key, {"contractor_name": key, "worker_days": 0, "total_hours": 0.0, "open": 0})
        r["worker_days"] += 1
        h = _hours(a)
        if h is None:
            r["open"] += 1
        else:
            r["total_hours"] = round(r["total_hours"] + h, 2)
    rows = sorted(by_contractor.values(), key=lambda r: -r["worker_days"])
    return {
        "start": start.isoformat(), "end": end.isoformat(), "contractors": rows,
        "worker_days": sum(r["worker_days"] for r in rows),
        "total_hours": round(sum(r["total_hours"] for r in rows), 2),
    }


@router.get("/company/report/export-link")
def export_link(start: date = Query(...), end: date = Query(...), company: Company = Depends(get_company)):
    token = _link_token(str(company.company_id), "company_export")
    return {"url": f"{_public_base()}/mobile/company/report/export.csv?token={token}&start={start}&end={end}"}


@router.get("/company/report/export.csv")
def export_csv(token: str, start: date, end: date, db: Session = Depends(get_db)):
    company_id = _check_link_token(token, "company_export")
    company = db.query(Company).filter(Company.company_id == company_id).first()
    if not company:
        raise HTTPException(status_code=404, detail="Company not found")
    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow(["Date", "Shift", "Contractor", "Worker", "Phone", "Check in", "Check out", "Hours", "On roster"])
    for a in _report_rows(db, company, start, end):
        o = _attendance_out(a)
        w.writerow([o["shift_date"], o["shift_name"] or "", o["contractor_name"] or "", o["worker_name"],
                    o["worker_phone"], (o["check_in_at"] or "")[11:16], (o["check_out_at"] or "")[11:16],
                    o["hours"] if o["hours"] is not None else "", "yes" if o["rostered"] else "no"])
    filename = f"chowk-attendance-{start}-to-{end}.csv"
    return Response(content=buf.getvalue(), media_type="text/csv",
                    headers={"Content-Disposition": f'attachment; filename="{filename}"'})


# ══ Labour contractor: crew roster + assigning workers to shifts ═════════════

def _roster_out(w: Worker) -> dict:
    return {"worker_id": str(w.worker_id), "name": w.name, "phone": w.phone,
            "skills": w.skills or [], "has_app": bool(w.phone_verified)}


@router.get("/contractor/roster")
def get_roster(db: Session = Depends(get_db), contractor: Contractor = Depends(get_mobile_contractor)):
    links = (db.query(ContractorWorker).filter(ContractorWorker.contractor_id == contractor.contractor_id)
             .order_by(ContractorWorker.created_at.desc()).all())
    return [_roster_out(l.worker) for l in links]


@router.post("/contractor/roster", status_code=201)
def add_to_roster(body: RosterAdd, db: Session = Depends(get_db),
                  contractor: Contractor = Depends(get_mobile_contractor)):
    if db.query(Contractor).filter(Contractor.phone == body.phone).first():
        raise HTTPException(status_code=400, detail="This phone is registered as a contractor, not a worker")
    worker = db.query(Worker).filter(Worker.phone == body.phone).first()
    if not worker:
        # Workers without the app: created here, they can still log in later with this phone via OTP.
        worker = Worker(name=body.name.strip(), phone=body.phone, skills=[body.skill.value],
                        city=contractor.city, daily_rate=0, phone_verified=False)
        db.add(worker)
        db.flush()
    if not db.query(ContractorWorker).filter_by(contractor_id=contractor.contractor_id, worker_id=worker.worker_id).first():
        db.add(ContractorWorker(contractor_id=contractor.contractor_id, worker_id=worker.worker_id))
    db.commit()
    return _roster_out(worker)


@router.delete("/contractor/roster/{worker_id}")
def remove_from_roster(worker_id: str, db: Session = Depends(get_db),
                       contractor: Contractor = Depends(get_mobile_contractor)):
    db.query(ContractorWorker).filter_by(contractor_id=contractor.contractor_id, worker_id=worker_id).delete()
    db.commit()
    return {"message": "Removed"}


@router.get("/contractor/roster/cards-link")
def cards_link(contractor: Contractor = Depends(get_mobile_contractor)):
    token = _link_token(str(contractor.contractor_id), "roster_cards")
    return {"url": f"{_public_base()}/mobile/contractor/roster/cards?token={token}"}


@router.get("/contractor/roster/cards", response_class=HTMLResponse)
def roster_cards(token: str, db: Session = Depends(get_db)):
    """Printable A4 page of gate-pass QR cards for the contractor's crew."""
    contractor_id = _check_link_token(token, "roster_cards")
    contractor = db.query(Contractor).filter(Contractor.contractor_id == contractor_id).first()
    links = db.query(ContractorWorker).filter(ContractorWorker.contractor_id == contractor_id).all()
    from html import escape
    cards = "".join(
        f'<div class="card"><img src="{worker_qr_data_uri(l.worker.worker_id)}"/>'
        f'<div class="name">{escape(l.worker.name)}</div><div class="meta">{escape(l.worker.phone)}</div>'
        f'<div class="meta">{escape(contractor.name)}</div><div class="brand">Chowk gate pass</div></div>'
        for l in links
    ) or "<p>No workers in your crew yet.</p>"
    return f"""<!DOCTYPE html><html><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Chowk gate passes — {escape(contractor.name)}</title>
<style>
body{{font-family:-apple-system,Segoe UI,sans-serif;margin:16px;color:#1a1a1a}}
.bar{{display:flex;justify-content:space-between;align-items:center;margin-bottom:12px}}
button{{background:#E85C1A;color:#fff;border:0;border-radius:8px;padding:10px 16px;font-size:15px}}
.grid{{display:grid;grid-template-columns:repeat(auto-fill,minmax(180px,1fr));gap:10px}}
.card{{border:1px dashed #999;border-radius:10px;padding:10px;text-align:center;break-inside:avoid}}
.card img{{width:150px;height:150px}}
.name{{font-weight:700;font-size:16px}}.meta{{font-size:12px;color:#555}}
.brand{{font-size:11px;color:#E85C1A;font-weight:700;margin-top:4px}}
@media print{{.bar{{display:none}}.grid{{grid-template-columns:repeat(3,1fr)}}}}
</style></head><body>
<div class="bar"><h3>Gate passes · {escape(contractor.name)} ({len(links)})</h3>
<button onclick="window.print()">Print</button></div>
<div class="grid">{cards}</div></body></html>"""


@router.post("/contractor/jobs/{job_id}/assign")
async def assign_workers(
    job_id: str,
    body: AssignIn,
    background_tasks: BackgroundTasks,
    db: Session = Depends(get_db),
    contractor: Contractor = Depends(get_mobile_contractor),
):
    job = db.query(Job).filter(Job.job_id == job_id, Job.contractor_id == contractor.contractor_id).first()
    if not job:
        raise HTTPException(status_code=404, detail="Job not found")
    if job.status == JobStatus.cancelled:
        raise HTTPException(status_code=400, detail="This job is cancelled")
    crew = {str(l.worker_id) for l in
            db.query(ContractorWorker).filter(ContractorWorker.contractor_id == contractor.contractor_id).all()}
    new_phones = []
    for wid in body.worker_ids:
        if wid not in crew:
            raise HTTPException(status_code=400, detail="Worker is not in your crew")
        app = db.query(Application).filter_by(job_id=job.job_id, worker_id=wid).first()
        if app and app.status == ApplicationStatus.accepted:
            continue
        if not app:
            app = Application(job_id=job.job_id, worker_id=wid)
            db.add(app)
        app.status = ApplicationStatus.accepted
        new_phones.append(db.query(Worker).filter(Worker.worker_id == wid).first().phone)
    db.flush()
    _sync_job_fill(db, job)
    db.commit()
    if new_phones:
        when = job.job_date.strftime("%a %d %b") + (f" at {job.start_time.strftime('%I:%M %p')}" if job.start_time else "")
        background_tasks.add_task(_notify_phones, new_phones, "You're on a shift",
                                  f"{job.title or 'Shift'} — {when}, {job.location}. Show your Chowk gate pass QR at the gate.")
    return {"confirmed_count": job.confirmed_count, "required_count": job.required_count, "status": job.status.value}


@router.post("/contractor/jobs/{job_id}/unassign/{worker_id}")
def unassign_worker(job_id: str, worker_id: str, db: Session = Depends(get_db),
                    contractor: Contractor = Depends(get_mobile_contractor)):
    job = db.query(Job).filter(Job.job_id == job_id, Job.contractor_id == contractor.contractor_id).first()
    if not job:
        raise HTTPException(status_code=404, detail="Job not found")
    app = db.query(Application).filter_by(job_id=job.job_id, worker_id=worker_id).first()
    if app:
        app.status = ApplicationStatus.rejected
        db.flush()
        _sync_job_fill(db, job)
        db.commit()
    return {"confirmed_count": job.confirmed_count, "required_count": job.required_count}


# ══ Worker: own gate pass ════════════════════════════════════════════════════

@router.get("/worker/qr.png")
def my_qr(worker: Worker = Depends(get_current_worker)):
    return Response(content=worker_qr_png(worker.worker_id), media_type="image/png",
                    headers={"Cache-Control": "private, max-age=86400"})
