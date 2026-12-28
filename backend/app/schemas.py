from datetime import datetime
from typing import List, Optional

from pydantic import BaseModel, ConfigDict


class CollectorOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    ghana_card: str
    tricycle_number: str
    tricycle_colour: str
    tricycle_plate: Optional[str] = None
    tricycle_photo: Optional[str] = None
    is_approved: bool


class HouseOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    house_number: str
    region: str
    location: str
    landmark: Optional[str] = None
    gps_lat: Optional[float] = None
    gps_lng: Optional[float] = None


class UserOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    full_name: str
    phone: str
    role: str
    photo: Optional[str] = None
    region: Optional[str] = None
    location: Optional[str] = None
    is_approved: bool
    is_active: bool
    created_at: datetime
    collector_profile: Optional[CollectorOut] = None
    houses: List[HouseOut] = []


class LoginRequest(BaseModel):
    phone: str
    password: str


class LoginResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    user: UserOut


class MessageResponse(BaseModel):
    message: str

class CollectionOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    house_id: int
    collector_id: Optional[int] = None
    status: str
    request_date: datetime
    accepted_date: Optional[datetime] = None
    collected_date: Optional[datetime] = None
    confirmed_by_owner: Optional[bool] = None
    owner_note: Optional[str] = None
    request_lat: Optional[float] = None
    request_lng: Optional[float] = None
    # enriched
    house_number: Optional[str] = None
    region: Optional[str] = None
    location: Optional[str] = None
    landmark: Optional[str] = None
    owner_name: Optional[str] = None
    owner_phone: Optional[str] = None
    collector_name: Optional[str] = None
    collector_phone: Optional[str] = None
    tricycle_number: Optional[str] = None
    tricycle_colour: Optional[str] = None
    distance_km: Optional[float] = None


class RequestCollectionIn(BaseModel):
    lat: Optional[float] = None
    lng: Optional[float] = None


class CollectorLocationIn(BaseModel):
    lat: float
    lng: float


class ConfirmCollectionIn(BaseModel):
    confirmed: bool
    note: Optional[str] = None
    
class TrackingPingIn(BaseModel):
    lat: float
    lng: float


class TrackingOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    collector_id: int
    collector_name: Optional[str] = None
    collector_phone: Optional[str] = None
    tricycle_number: Optional[str] = None
    tricycle_colour: Optional[str] = None
    lat: float
    lng: float
    updated_at: datetime
    is_busy: bool = False  # True if collector has an on_the_way job
    
class ReportCreateIn(BaseModel):
    reported_id: int
    collection_id: Optional[int] = None
    type: str
    reason: str


class ReportOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    reporter_id: int
    reported_id: int
    collection_id: Optional[int] = None
    type: str
    reason: str
    photo: Optional[str] = None
    status: str
    admin_note: Optional[str] = None
    created_at: datetime
    resolved_at: Optional[datetime] = None
    reporter_name: Optional[str] = None
    reporter_role: Optional[str] = None
    reported_name: Optional[str] = None
    reported_role: Optional[str] = None


class ReportResolveIn(BaseModel):
    status: str = "resolved"     # resolved | dismissed
    admin_note: Optional[str] = None


class PaymentCreateIn(BaseModel):
    collection_id: Optional[int] = None
    amount: float
    method: str = "cash"
    reference: Optional[str] = None


class PaymentOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    house_id: int
    collection_id: Optional[int] = None
    amount: float
    method: str
    reference: Optional[str] = None
    paid_at: datetime
    house_number: Optional[str] = None
    collector_name: Optional[str] = None
    tricycle_number: Optional[str] = None


class RatingCreateIn(BaseModel):
    collection_id: int
    stars: int
    comment: Optional[str] = None


class RatingOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    collection_id: int
    collector_id: int
    house_owner_id: int
    stars: int
    comment: Optional[str] = None
    created_at: datetime


class CollectorStatsOut(BaseModel):
    collector_id: int
    average_stars: float
    total_ratings: int
    total_collections: int
    
class ScheduleIn(BaseModel):
    days: str            # "mon,wed,fri"
    is_active: bool = True


class ScheduleOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    house_id: int
    days: str
    is_active: bool
    created_at: datetime


class NotificationLogOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    channel: str
    to_phone: str
    message: str
    provider: str
    status: str
    error: Optional[str] = None
    created_at: datetime


class ReceiptOut(BaseModel):
    payment_id: int
    date: datetime
    house_number: str
    house_location: str
    house_region: str
    owner_name: str
    owner_phone: str
    amount: float
    method: str
    reference: Optional[str] = None
    collector_name: Optional[str] = None
    tricycle_number: Optional[str] = None
    collection_date: Optional[datetime] = None
    
# ---------- Dump & Trips ----------
class DumpSiteIn(BaseModel):
    name: str
    region: str
    location: str
    landmark: Optional[str] = None
    gps_lat: Optional[float] = None
    gps_lng: Optional[float] = None
    capacity_tons: Optional[float] = None
    is_active: bool = True


class DumpSiteOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    name: str
    region: str
    location: str
    landmark: Optional[str] = None
    gps_lat: Optional[float] = None
    gps_lng: Optional[float] = None
    photo: Optional[str] = None
    capacity_tons: Optional[float] = None
    is_active: bool
    created_at: datetime


class TripStopOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    stop_order: int
    house_id: Optional[int] = None
    collection_id: Optional[int] = None
    lat: Optional[float] = None
    lng: Optional[float] = None
    arrived_at: Optional[datetime] = None
    photo: Optional[str] = None
    house_number: Optional[str] = None
    location: Optional[str] = None
    region: Optional[str] = None


class TripOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    collector_id: int
    status: str
    started_at: datetime
    ended_at: Optional[datetime] = None
    total_houses: int = 0
    total_distance_km: float = 0.0
    collector_name: Optional[str] = None
    tricycle_number: Optional[str] = None
    tricycle_colour: Optional[str] = None
    stops: List[TripStopOut] = []
    dump_logs: List["DumpLogOut"] = []


class DumpLogIn(BaseModel):
    dump_site_id: int
    lat: Optional[float] = None
    lng: Optional[float] = None
    note: Optional[str] = None


class DumpLogOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    trip_id: int
    collector_id: int
    dump_site_id: int
    lat: Optional[float] = None
    lng: Optional[float] = None
    photo: Optional[str] = None
    note: Optional[str] = None
    dumped_at: datetime
    dump_site_name: Optional[str] = None
    dump_site_location: Optional[str] = None
    dump_site_region: Optional[str] = None
    collector_name: Optional[str] = None
    tricycle_number: Optional[str] = None


TripOut.model_rebuild()

class DeleteRequestIn(BaseModel):
    reason: Optional[str] = None


class DeleteRequestOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    user_id: int
    reason: Optional[str] = None
    status: str
    admin_note: Optional[str] = None
    created_at: datetime
    resolved_at: Optional[datetime] = None
    user_name: Optional[str] = None
    user_phone: Optional[str] = None
    user_role: Optional[str] = None


class DeleteResolveIn(BaseModel):
    approve: bool
    admin_note: Optional[str] = None