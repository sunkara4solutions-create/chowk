import uuid
from datetime import datetime, date, time
from sqlalchemy import (
    Column, String, Integer, Float, Boolean, DateTime, Date, Time,
    ForeignKey, Text, Enum as SAEnum, UniqueConstraint, JSON
)
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import relationship
from app.database import Base
import enum


class SkillEnum(str, enum.Enum):
    painter = "painter"
    mason = "mason"
    electrician = "electrician"
    plumber = "plumber"
    carpenter = "carpenter"
    welder = "welder"
    tiles_worker = "tiles_worker"
    helper = "helper"
    construction_laborer = "construction_laborer"


class JobStatus(str, enum.Enum):
    open = "open"
    filled = "filled"
    cancelled = "cancelled"
    completed = "completed"


class ApplicationStatus(str, enum.Enum):
    pending = "pending"
    accepted = "accepted"
    rejected = "rejected"


class NotificationStatus(str, enum.Enum):
    pending = "pending"
    sent = "sent"
    delivered = "delivered"
    failed = "failed"


class BotState(str, enum.Enum):
    new = "new"
    reg_language = "reg_language"
    role_select = "role_select"
    # Worker registration
    reg_name = "reg_name"
    reg_skill = "reg_skill"
    reg_experience = "reg_experience"
    reg_daily_rate = "reg_daily_rate"
    reg_city = "reg_city"
    registered = "registered"
    awaiting_job_response = "awaiting_job_response"
    # Contractor registration + job posting
    con_name = "con_name"
    con_company = "con_company"
    con_city = "con_city"
    contractor = "contractor"
    con_awaiting_confirm = "con_awaiting_confirm"
    # Hire flow (individual job posting — worker or contractor)
    hire_title = "hire_title"
    hire_skill = "hire_skill"
    hire_date = "hire_date"
    hire_location = "hire_location"
    hire_city = "hire_city"
    hire_rate = "hire_rate"
    hire_confirm = "hire_confirm"


class Worker(Base):
    __tablename__ = "workers"

    worker_id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    name = Column(String(100), nullable=False)
    phone = Column(String(15), unique=True, nullable=False, index=True)
    skills = Column(JSON, nullable=False, default=list)
    city = Column(String(100), nullable=False, index=True)
    village = Column(String(100))
    experience = Column(Integer, default=0)
    daily_rate = Column(Integer, nullable=False)
    is_available = Column(Boolean, default=True)
    is_active = Column(Boolean, default=True)
    state = Column(String(50), default="Andhra Pradesh")
    latitude = Column(Float, nullable=True)
    longitude = Column(Float, nullable=True)
    phone_verified = Column(Boolean, default=True)
    location_verified = Column(Boolean, default=False)
    aadhaar_verified = Column(Boolean, default=False)
    aadhaar_last4 = Column(String(4), nullable=True)
    whatsapp_primary = Column(Boolean, default=False)
    referral_source = Column(String(200), nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    average_rating = Column(Float, nullable=True)
    review_count = Column(Integer, default=0)

    applications = relationship("Application", back_populates="worker")
    notifications = relationship("Notification", back_populates="worker")
    bids = relationship("Bid", back_populates="worker")
    reviews = relationship("Review", back_populates="worker")


class Contractor(Base):
    __tablename__ = "contractors"

    contractor_id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    name = Column(String(100), nullable=False)
    company_name = Column(String(200))
    phone = Column(String(15), unique=True, nullable=False, index=True)
    city = Column(String(100), nullable=False)
    business_type = Column(String(100))
    state = Column(String(50), default="Andhra Pradesh")
    password_hash = Column(String(256), nullable=False)
    is_active = Column(Boolean, default=True)
    phone_verified = Column(Boolean, default=True)
    aadhaar_verified = Column(Boolean, default=False)
    aadhaar_last4 = Column(String(4), nullable=True)
    whatsapp_primary = Column(Boolean, default=False)
    referral_source = Column(String(200), nullable=True)
    latitude = Column(Float, nullable=True)
    longitude = Column(Float, nullable=True)
    location_verified = Column(Boolean, default=False)
    created_at = Column(DateTime, default=datetime.utcnow)

    jobs = relationship("Job", back_populates="contractor")


class Job(Base):
    __tablename__ = "jobs"

    job_id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    contractor_id = Column(UUID(as_uuid=True), ForeignKey("contractors.contractor_id"), nullable=True)
    # individual job fields (job_type='individual')
    job_type = Column(String(20), default='contractor', nullable=False)
    poster_phone = Column(String(15), nullable=True)
    poster_name = Column(String(100), nullable=True)
    title = Column(String(200), nullable=True)
    skill = Column(SAEnum(SkillEnum), nullable=False)
    required_count = Column(Integer, nullable=False)
    confirmed_count = Column(Integer, default=0)
    job_date = Column(Date, nullable=False)
    rate = Column(Integer, nullable=False, default=0)
    location = Column(String(300), nullable=False)
    city = Column(String(100), nullable=False, index=True)
    start_time = Column(Time)
    description = Column(Text)
    status = Column(SAEnum(JobStatus), default=JobStatus.open, index=True)
    created_at = Column(DateTime, default=datetime.utcnow)
    expires_at = Column(DateTime)

    contractor = relationship("Contractor", back_populates="jobs")
    applications = relationship("Application", back_populates="job")
    notifications = relationship("Notification", back_populates="job")
    bids = relationship("Bid", back_populates="job")

    @property
    def bid_count(self) -> int:
        return len(self.bids)


class Bid(Base):
    __tablename__ = "bids"

    bid_id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    job_id = Column(UUID(as_uuid=True), ForeignKey("jobs.job_id"), nullable=False)
    worker_id = Column(UUID(as_uuid=True), ForeignKey("workers.worker_id"), nullable=False)
    amount = Column(Integer, nullable=False)
    message = Column(Text, nullable=True)
    status = Column(String(20), default='pending', nullable=False)  # pending | accepted | rejected
    created_at = Column(DateTime, default=datetime.utcnow)

    job = relationship("Job", back_populates="bids")
    worker = relationship("Worker", back_populates="bids")


class Review(Base):
    __tablename__ = "reviews"

    review_id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    job_id = Column(UUID(as_uuid=True), ForeignKey("jobs.job_id"), nullable=False)
    worker_id = Column(UUID(as_uuid=True), ForeignKey("workers.worker_id"), nullable=False)
    reviewer_phone = Column(String(15), nullable=False)
    rating = Column(Integer, nullable=False)  # 1–5
    comment = Column(Text, nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow)

    worker = relationship("Worker", back_populates="reviews")


class Application(Base):
    __tablename__ = "applications"

    application_id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    job_id = Column(UUID(as_uuid=True), ForeignKey("jobs.job_id"), nullable=False)
    worker_id = Column(UUID(as_uuid=True), ForeignKey("workers.worker_id"), nullable=False)
    status = Column(SAEnum(ApplicationStatus), default=ApplicationStatus.pending)
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    __table_args__ = (UniqueConstraint("job_id", "worker_id", name="uq_job_worker"),)

    job = relationship("Job", back_populates="applications")
    worker = relationship("Worker", back_populates="applications")


class Notification(Base):
    __tablename__ = "notifications"

    notification_id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    worker_id = Column(UUID(as_uuid=True), ForeignKey("workers.worker_id"), nullable=False)
    job_id = Column(UUID(as_uuid=True), ForeignKey("jobs.job_id"), nullable=False)
    status = Column(SAEnum(NotificationStatus), default=NotificationStatus.pending)
    whatsapp_message_id = Column(String(200))
    sent_at = Column(DateTime)
    created_at = Column(DateTime, default=datetime.utcnow)

    worker = relationship("Worker", back_populates="notifications")
    job = relationship("Job", back_populates="notifications")


class WhatsAppSession(Base):
    __tablename__ = "whatsapp_sessions"

    phone = Column(String(15), primary_key=True)
    bot_state = Column(SAEnum(BotState), default=BotState.new)
    context = Column(JSON, default=dict)
    pending_job_id = Column(UUID(as_uuid=True), ForeignKey("jobs.job_id"), nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)


class Admin(Base):
    __tablename__ = "admins"

    admin_id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    phone = Column(String(15), unique=True, nullable=False)
    password_hash = Column(String(256), nullable=False)
    is_active = Column(Boolean, default=True)
    created_at = Column(DateTime, default=datetime.utcnow)


class ProcessedMessage(Base):
    __tablename__ = "processed_messages"

    message_id = Column(String(200), primary_key=True)
    processed_at = Column(DateTime, default=datetime.utcnow)


class DeviceToken(Base):
    __tablename__ = "device_tokens"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    phone = Column(String(15), nullable=False, index=True)
    token = Column(String(500), nullable=False)
    platform = Column(String(10), default="android")
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    __table_args__ = (UniqueConstraint("phone", "token", name="uq_phone_token"),)


class OtpCode(Base):
    __tablename__ = "otp_codes"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    phone = Column(String(20), nullable=False, index=True)
    code = Column(String(6), nullable=False)
    expires_at = Column(DateTime, nullable=False)
    used = Column(Boolean, default=False)
    created_at = Column(DateTime, default=datetime.utcnow)


# ── Company shift staffing (e.g. a factory that hires through labour contractors) ──

class Company(Base):
    """A business that plans daily shifts and sources workers via labour contractors.
    It logs in through its own Contractor account (owner_contractor_id)."""
    __tablename__ = "companies"

    company_id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    owner_contractor_id = Column(UUID(as_uuid=True), ForeignKey("contractors.contractor_id"), unique=True, nullable=False)
    name = Column(String(200), nullable=False)
    created_at = Column(DateTime, default=datetime.utcnow)

    owner = relationship("Contractor", foreign_keys=[owner_contractor_id])


class CompanyContractor(Base):
    """Labour contractors that supply workers to a company."""
    __tablename__ = "company_contractors"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    company_id = Column(UUID(as_uuid=True), ForeignKey("companies.company_id"), nullable=False, index=True)
    contractor_id = Column(UUID(as_uuid=True), ForeignKey("contractors.contractor_id"), nullable=False, index=True)
    created_at = Column(DateTime, default=datetime.utcnow)

    contractor = relationship("Contractor")

    __table_args__ = (UniqueConstraint("company_id", "contractor_id", name="uq_company_contractor"),)


class ShiftDemand(Base):
    """How many workers a company needs for one shift on one date."""
    __tablename__ = "shift_demands"

    demand_id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    company_id = Column(UUID(as_uuid=True), ForeignKey("companies.company_id"), nullable=False, index=True)
    shift_date = Column(Date, nullable=False, index=True)
    shift_name = Column(String(50), nullable=False)
    start_time = Column(Time, nullable=False)
    end_time = Column(Time, nullable=False)
    skill = Column(SAEnum(SkillEnum), nullable=False)
    required_count = Column(Integer, nullable=False)
    rate = Column(Integer, nullable=False, default=0)
    location = Column(String(300), nullable=False)
    notes = Column(Text, nullable=True)
    status = Column(String(20), default="open", nullable=False)  # open | cancelled
    created_at = Column(DateTime, default=datetime.utcnow)

    company = relationship("Company")
    allocations = relationship("ShiftAllocation", back_populates="demand")


class ShiftAllocation(Base):
    """Share of a shift demand given to one labour contractor; backed by a normal Job
    so the contractor fills it with the existing applications flow."""
    __tablename__ = "shift_allocations"

    allocation_id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    demand_id = Column(UUID(as_uuid=True), ForeignKey("shift_demands.demand_id"), nullable=False, index=True)
    contractor_id = Column(UUID(as_uuid=True), ForeignKey("contractors.contractor_id"), nullable=False, index=True)
    job_id = Column(UUID(as_uuid=True), ForeignKey("jobs.job_id"), nullable=False, unique=True)
    count = Column(Integer, nullable=False)
    created_at = Column(DateTime, default=datetime.utcnow)

    demand = relationship("ShiftDemand", back_populates="allocations")
    contractor = relationship("Contractor")
    job = relationship("Job")

    __table_args__ = (UniqueConstraint("demand_id", "contractor_id", name="uq_demand_contractor"),)


class ContractorWorker(Base):
    """A labour contractor's own crew — workers may not have the app (printed QR card)."""
    __tablename__ = "contractor_workers"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    contractor_id = Column(UUID(as_uuid=True), ForeignKey("contractors.contractor_id"), nullable=False, index=True)
    worker_id = Column(UUID(as_uuid=True), ForeignKey("workers.worker_id"), nullable=False, index=True)
    created_at = Column(DateTime, default=datetime.utcnow)

    worker = relationship("Worker")

    __table_args__ = (UniqueConstraint("contractor_id", "worker_id", name="uq_contractor_worker"),)


class Attendance(Base):
    """One gate check-in (and later check-out) of a worker at a company."""
    __tablename__ = "attendance"

    attendance_id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    company_id = Column(UUID(as_uuid=True), ForeignKey("companies.company_id"), nullable=False, index=True)
    worker_id = Column(UUID(as_uuid=True), ForeignKey("workers.worker_id"), nullable=False, index=True)
    demand_id = Column(UUID(as_uuid=True), ForeignKey("shift_demands.demand_id"), nullable=True, index=True)
    contractor_id = Column(UUID(as_uuid=True), ForeignKey("contractors.contractor_id"), nullable=True)
    shift_date = Column(Date, nullable=False, index=True)
    check_in_at = Column(DateTime, nullable=False)
    check_out_at = Column(DateTime, nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow)

    worker = relationship("Worker")
    demand = relationship("ShiftDemand")
    contractor = relationship("Contractor")
