from datetime import datetime
from enum import Enum

from sqlalchemy import Boolean, Column, DateTime, Float, ForeignKey, Integer, String
from sqlalchemy.orm import relationship

from .database import Base


class UserRole(str, Enum):
    ADMIN = "admin"
    COLLECTOR = "collector"
    HOUSE_OWNER = "house_owner"


class CollectionStatus(str, Enum):
    WAITING = "waiting"
    ON_THE_WAY = "on_the_way"
    COLLECTED = "collected"
    MISSED = "missed"


class User(Base):
    __tablename__ = "users"

    id = Column(Integer, primary_key=True, index=True)
    full_name = Column(String, nullable=False)
    phone = Column(String, unique=True, index=True, nullable=False)
    password_hash = Column(String, nullable=False)
    role = Column(String, nullable=False, default=UserRole.HOUSE_OWNER.value)
    photo = Column(String, nullable=True)
    region = Column(String, nullable=True)
    location = Column(String, nullable=True)
    is_approved = Column(Boolean, default=False)
    is_active = Column(Boolean, default=True)
    created_at = Column(DateTime, default=datetime.utcnow)

    collector_profile = relationship(
        "Collector", back_populates="user", uselist=False, cascade="all, delete-orphan"
    )
    houses = relationship("House", back_populates="owner", cascade="all, delete-orphan")


class Collector(Base):
    __tablename__ = "collectors"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id"), unique=True, nullable=False)
    ghana_card = Column(String, nullable=False)
    tricycle_number = Column(String, nullable=False)
    tricycle_colour = Column(String, nullable=False)
    tricycle_plate = Column(String, nullable=True)
    tricycle_photo = Column(String, nullable=True)
    is_approved = Column(Boolean, default=False)

    user = relationship("User", back_populates="collector_profile")


class House(Base):
    __tablename__ = "houses"

    id = Column(Integer, primary_key=True, index=True)
    owner_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    house_number = Column(String, nullable=False)
    region = Column(String, nullable=False)
    location = Column(String, nullable=False)
    landmark = Column(String, nullable=True)
    gps_lat = Column(Float, nullable=True)
    gps_lng = Column(Float, nullable=True)

    owner = relationship("User", back_populates="houses")
    
class Collection(Base):
    __tablename__ = "collections"

    id = Column(Integer, primary_key=True, index=True)
    house_id = Column(Integer, ForeignKey("houses.id"), nullable=False)
    collector_id = Column(Integer, ForeignKey("users.id"), nullable=True)
    status = Column(String, nullable=False, default=CollectionStatus.WAITING.value)
    request_date = Column(DateTime, default=datetime.utcnow)
    accepted_date = Column(DateTime, nullable=True)
    collected_date = Column(DateTime, nullable=True)
    confirmed_by_owner = Column(Boolean, nullable=True)  # None=not yet, True/False
    owner_note = Column(String, nullable=True)
    request_lat = Column(Float, nullable=True)
    request_lng = Column(Float, nullable=True)

    house = relationship("House")
    collector = relationship("User", foreign_keys=[collector_id])
    
class Tracking(Base):
    __tablename__ = "tracking"

    id = Column(Integer, primary_key=True, index=True)
    collector_id = Column(Integer, ForeignKey("users.id"), nullable=False, index=True)
    lat = Column(Float, nullable=False)
    lng = Column(Float, nullable=False)
    updated_at = Column(DateTime, default=datetime.utcnow, index=True)
    
class ReportStatus(str, Enum):
    PENDING = "pending"
    RESOLVED = "resolved"
    DISMISSED = "dismissed"


class PaymentMethod(str, Enum):
    CASH = "cash"
    MOMO = "momo"
    CARD = "card"


class Report(Base):
    __tablename__ = "reports"

    id = Column(Integer, primary_key=True, index=True)
    reporter_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    reported_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    collection_id = Column(Integer, ForeignKey("collections.id"), nullable=True)
    type = Column(String, nullable=False)           # e.g. "refused_pay", "rude", "no_show"
    reason = Column(String, nullable=False)
    photo = Column(String, nullable=True)
    status = Column(String, default=ReportStatus.PENDING.value)
    admin_note = Column(String, nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow)
    resolved_at = Column(DateTime, nullable=True)

    reporter = relationship("User", foreign_keys=[reporter_id])
    reported = relationship("User", foreign_keys=[reported_id])


class Payment(Base):
    __tablename__ = "payments"

    id = Column(Integer, primary_key=True, index=True)
    house_id = Column(Integer, ForeignKey("houses.id"), nullable=False)
    collection_id = Column(Integer, ForeignKey("collections.id"), nullable=True)
    amount = Column(Float, nullable=False)
    method = Column(String, nullable=False, default=PaymentMethod.CASH.value)
    reference = Column(String, nullable=True)
    paid_at = Column(DateTime, default=datetime.utcnow)
    recorded_by = Column(Integer, ForeignKey("users.id"), nullable=True)

    house = relationship("House")
    collection = relationship("Collection")


class Rating(Base):
    __tablename__ = "ratings"

    id = Column(Integer, primary_key=True, index=True)
    collection_id = Column(Integer, ForeignKey("collections.id"), unique=True, nullable=False)
    collector_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    house_owner_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    stars = Column(Integer, nullable=False)      # 1..5
    comment = Column(String, nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow)

    collection = relationship("Collection")
    
class Schedule(Base):
    __tablename__ = "schedules"

    id = Column(Integer, primary_key=True, index=True)
    house_id = Column(Integer, ForeignKey("houses.id"), unique=True, nullable=False)
    days = Column(String, nullable=False, default="")  # comma list: "mon,thu"
    is_active = Column(Boolean, default=True)
    created_at = Column(DateTime, default=datetime.utcnow)
    last_run_date = Column(String, nullable=True)       # "YYYY-MM-DD" to avoid dup

    house = relationship("House")


class NotificationLog(Base):
    __tablename__ = "notification_logs"

    id = Column(Integer, primary_key=True, index=True)
    channel = Column(String, nullable=False)       # sms | whatsapp | console
    to_phone = Column(String, nullable=False)
    message = Column(String, nullable=False)
    provider = Column(String, nullable=False)
    status = Column(String, default="sent")        # sent | failed | simulated
    error = Column(String, nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow)
    
class TripStatus(str, Enum):
    ACTIVE = "active"        # collecting
    DUMPING = "dumping"      # on the way to dump
    COMPLETED = "completed"  # dumped and closed


class DumpSite(Base):
    __tablename__ = "dump_sites"

    id = Column(Integer, primary_key=True, index=True)
    name = Column(String, nullable=False)                 # e.g. "Anaji Dump Yard"
    region = Column(String, nullable=False)
    location = Column(String, nullable=False)
    landmark = Column(String, nullable=True)
    gps_lat = Column(Float, nullable=True)
    gps_lng = Column(Float, nullable=True)
    photo = Column(String, nullable=True)                 # site photo
    capacity_tons = Column(Float, nullable=True)
    is_active = Column(Boolean, default=True)
    created_at = Column(DateTime, default=datetime.utcnow)


class Trip(Base):
    __tablename__ = "trips"

    id = Column(Integer, primary_key=True, index=True)
    collector_id = Column(Integer, ForeignKey("users.id"), nullable=False, index=True)
    status = Column(String, default=TripStatus.ACTIVE.value)
    started_at = Column(DateTime, default=datetime.utcnow)
    ended_at = Column(DateTime, nullable=True)
    total_houses = Column(Integer, default=0)
    total_distance_km = Column(Float, default=0.0)

    collector = relationship("User")


class TripStop(Base):
    __tablename__ = "trip_stops"

    id = Column(Integer, primary_key=True, index=True)
    trip_id = Column(Integer, ForeignKey("trips.id"), nullable=False, index=True)
    collection_id = Column(Integer, ForeignKey("collections.id"), nullable=True)
    house_id = Column(Integer, ForeignKey("houses.id"), nullable=True)
    stop_order = Column(Integer, nullable=False)         # 1, 2, 3...
    lat = Column(Float, nullable=True)
    lng = Column(Float, nullable=True)
    arrived_at = Column(DateTime, nullable=True)
    photo = Column(String, nullable=True)                # optional proof photo

    trip = relationship("Trip")
    collection = relationship("Collection")
    house = relationship("House")


class DumpLog(Base):
    __tablename__ = "dump_logs"

    id = Column(Integer, primary_key=True, index=True)
    trip_id = Column(Integer, ForeignKey("trips.id"), nullable=False, index=True)
    collector_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    dump_site_id = Column(Integer, ForeignKey("dump_sites.id"), nullable=False)
    lat = Column(Float, nullable=True)
    lng = Column(Float, nullable=True)
    photo = Column(String, nullable=True)                # proof of dumping
    note = Column(String, nullable=True)
    dumped_at = Column(DateTime, default=datetime.utcnow)

    trip = relationship("Trip")
    dump_site = relationship("DumpSite")
    collector = relationship("User")
    
class DeleteRequestStatus(str, Enum):
    PENDING = "pending"
    APPROVED = "approved"
    REJECTED = "rejected"


class DeleteRequest(Base):
    __tablename__ = "delete_requests"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id"), unique=True, nullable=False)
    reason = Column(String, nullable=True)
    status = Column(String, default=DeleteRequestStatus.PENDING.value)
    admin_note = Column(String, nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow)
    resolved_at = Column(DateTime, nullable=True)

    user = relationship("User")