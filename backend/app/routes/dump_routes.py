from datetime import datetime
from math import asin, cos, radians, sin, sqrt
from typing import List, Optional

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
from sqlalchemy.orm import Session

from ..auth import get_current_user, require_admin, require_approved, save_upload, validate_region
from ..database import get_db
from ..models import (
    Collection,
    CollectionStatus,
    Collector,
    DumpLog,
    DumpSite,
    House,
    Trip,
    TripStatus,
    TripStop,
    User,
    UserRole,
)
from ..schemas import (
    DumpLogIn,
    DumpLogOut,
    DumpSiteIn,
    DumpSiteOut,
    MessageResponse,
    TripOut,
    TripStopOut,
)

router = APIRouter(prefix="/api/dump", tags=["dump"])


def _haversine(lat1, lng1, lat2, lng2) -> float:
    if None in (lat1, lng1, lat2, lng2):
        return 0.0
    R = 6371.0
    dlat, dlng = radians(lat2 - lat1), radians(lng2 - lng1)
    a = sin(dlat / 2) ** 2 + cos(radians(lat1)) * cos(radians(lat2)) * sin(dlng / 2) ** 2
    return round(2 * R * asin(sqrt(a)), 3)


def _enrich_dump(d: DumpLog) -> DumpLogOut:
    out = DumpLogOut.model_validate(d)
    if d.dump_site:
        out.dump_site_name = d.dump_site.name
        out.dump_site_location = d.dump_site.location
        out.dump_site_region = d.dump_site.region
    if d.collector:
        out.collector_name = d.collector.full_name
        cp = d.collector.collector_profile
        if cp:
            out.tricycle_number = cp.tricycle_number
    return out


def _enrich_trip(t: Trip, db: Session) -> TripOut:
    out = TripOut.model_validate(t)
    if t.collector:
        out.collector_name = t.collector.full_name
        cp = db.query(Collector).filter(Collector.user_id == t.collector_id).first()
        if cp:
            out.tricycle_number = cp.tricycle_number
            out.tricycle_colour = cp.tricycle_colour

    stops = db.query(TripStop).filter(TripStop.trip_id == t.id).order_by(TripStop.stop_order).all()
    stop_outs = []
    for s in stops:
        so = TripStopOut.model_validate(s)
        if s.house:
            so.house_number = s.house.house_number
            so.location = s.house.location
            so.region = s.house.region
        stop_outs.append(so)
    out.stops = stop_outs

    dumps = db.query(DumpLog).filter(DumpLog.trip_id == t.id).order_by(DumpLog.dumped_at).all()
    out.dump_logs = [_enrich_dump(d) for d in dumps]
    return out


def _get_active_trip(db: Session, collector_id: int) -> Optional[Trip]:
    return (
        db.query(Trip)
        .filter(
            Trip.collector_id == collector_id,
            Trip.status.in_([TripStatus.ACTIVE.value, TripStatus.DUMPING.value]),
        )
        .order_by(Trip.started_at.desc())
        .first()
    )


# ---------- DUMP SITES (admin manages, collectors view) ----------
@router.get("/sites", response_model=List[DumpSiteOut])
def list_sites(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return db.query(DumpSite).filter(DumpSite.is_active.is_(True)).order_by(DumpSite.name).all()


@router.post("/sites", response_model=DumpSiteOut, status_code=201)
async def create_site(
    name: str = Form(...),
    region: str = Form(...),
    location: str = Form(...),
    landmark: Optional[str] = Form(None),
    gps_lat: Optional[float] = Form(None),
    gps_lng: Optional[float] = Form(None),
    capacity_tons: Optional[float] = Form(None),
    is_active: bool = Form(True),
    photo: Optional[UploadFile] = File(None),
    admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    validate_region(region)
    site = DumpSite(
        name=name.strip(),
        region=region,
        location=location.strip(),
        landmark=landmark.strip() if landmark else None,
        gps_lat=gps_lat,
        gps_lng=gps_lng,
        capacity_tons=capacity_tons,
        is_active=is_active,
        photo=save_upload(photo),
    )
    db.add(site)
    db.commit()
    db.refresh(site)
    return site


@router.put("/sites/{site_id}", response_model=DumpSiteOut)
def update_site(
    site_id: int,
    payload: DumpSiteIn,
    admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    site = db.query(DumpSite).filter(DumpSite.id == site_id).first()
    if not site:
        raise HTTPException(404, "Dump site not found")
    validate_region(payload.region)
    site.name = payload.name.strip()
    site.region = payload.region
    site.location = payload.location.strip()
    site.landmark = payload.landmark
    site.gps_lat = payload.gps_lat
    site.gps_lng = payload.gps_lng
    site.capacity_tons = payload.capacity_tons
    site.is_active = payload.is_active
    db.commit()
    db.refresh(site)
    return site


@router.delete("/sites/{site_id}", response_model=MessageResponse)
def delete_site(
    site_id: int,
    admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    site = db.query(DumpSite).filter(DumpSite.id == site_id).first()
    if not site:
        raise HTTPException(404, "Dump site not found")
    db.delete(site)
    db.commit()
    return MessageResponse(message="Dump site removed")


# ---------- COLLECTOR: TRIPS ----------
@router.post("/trips/start", response_model=TripOut, status_code=201)
def start_trip(
    user: User = Depends(require_approved),
    db: Session = Depends(get_db),
):
    if user.role != UserRole.COLLECTOR.value:
        raise HTTPException(403, "Collector only")
    existing = _get_active_trip(db, user.id)
    if existing:
        return _enrich_trip(existing, db)

    trip = Trip(collector_id=user.id, status=TripStatus.ACTIVE.value)
    db.add(trip)
    db.commit()
    db.refresh(trip)
    return _enrich_trip(trip, db)


@router.get("/trips/active", response_model=Optional[TripOut])
def active_trip(
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    if user.role != UserRole.COLLECTOR.value:
        raise HTTPException(403, "Collector only")
    t = _get_active_trip(db, user.id)
    return _enrich_trip(t, db) if t else None


@router.get("/trips/my", response_model=List[TripOut])
def my_trips(
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    if user.role != UserRole.COLLECTOR.value:
        raise HTTPException(403, "Collector only")
    rows = (
        db.query(Trip)
        .filter(Trip.collector_id == user.id)
        .order_by(Trip.started_at.desc())
        .limit(50)
        .all()
    )
    return [_enrich_trip(t, db) for t in rows]


@router.post("/trips/{trip_id}/add-stop/{collection_id}", response_model=TripOut)
def add_stop(
    trip_id: int,
    collection_id: int,
    user: User = Depends(require_approved),
    db: Session = Depends(get_db),
):
    """Called automatically when collector accepts/collects a house."""
    trip = db.query(Trip).filter(Trip.id == trip_id).first()
    if not trip:
        raise HTTPException(404, "Trip not found")
    if trip.collector_id != user.id:
        raise HTTPException(403, "Not your trip")

    c = db.query(Collection).filter(Collection.id == collection_id).first()
    if not c:
        raise HTTPException(404, "Collection not found")
    if c.house_id is None:
        raise HTTPException(400, "No house on collection")

    house = db.query(House).filter(House.id == c.house_id).first()
    if not house:
        raise HTTPException(404, "House not found")

    existing = (
        db.query(TripStop)
        .filter(TripStop.trip_id == trip.id, TripStop.collection_id == c.id)
        .first()
    )
    if existing:
        return _enrich_trip(trip, db)

    count = db.query(TripStop).filter(TripStop.trip_id == trip.id).count()
    stop = TripStop(
        trip_id=trip.id,
        collection_id=c.id,
        house_id=house.id,
        stop_order=count + 1,
        lat=c.request_lat or house.gps_lat,
        lng=c.request_lng or house.gps_lng,
        arrived_at=datetime.utcnow(),
    )
    db.add(stop)

    # Update distance from previous stop
    prev = (
        db.query(TripStop)
        .filter(TripStop.trip_id == trip.id)
        .order_by(TripStop.stop_order.desc())
        .first()
    )
    if prev and prev.lat is not None and stop.lat is not None:
        trip.total_distance_km = (trip.total_distance_km or 0) + _haversine(
            prev.lat, prev.lng, stop.lat, stop.lng
        )
    trip.total_houses = count + 1
    db.commit()
    db.refresh(trip)
    return _enrich_trip(trip, db)


@router.post("/trips/{trip_id}/dump", response_model=TripOut)
async def dump_trip(
    trip_id: int,
    dump_site_id: int = Form(...),
    lat: Optional[float] = Form(None),
    lng: Optional[float] = Form(None),
    note: Optional[str] = Form(None),
    photo: Optional[UploadFile] = File(None),
    user: User = Depends(require_approved),
    db: Session = Depends(get_db),
):
    if user.role != UserRole.COLLECTOR.value:
        raise HTTPException(403, "Collector only")
    trip = db.query(Trip).filter(Trip.id == trip_id).first()
    if not trip:
        raise HTTPException(404, "Trip not found")
    if trip.collector_id != user.id:
        raise HTTPException(403, "Not your trip")

    site = db.query(DumpSite).filter(DumpSite.id == dump_site_id).first()
    if not site or not site.is_active:
        raise HTTPException(404, "Dump site not found or inactive")

    # Distance from last stop → dump site
    last_stop = (
        db.query(TripStop)
        .filter(TripStop.trip_id == trip.id)
        .order_by(TripStop.stop_order.desc())
        .first()
    )
    if last_stop and last_stop.lat is not None and site.gps_lat is not None:
        trip.total_distance_km = (trip.total_distance_km or 0) + _haversine(
            last_stop.lat, last_stop.lng, site.gps_lat, site.gps_lng
        )

    log = DumpLog(
        trip_id=trip.id,
        collector_id=user.id,
        dump_site_id=site.id,
        lat=lat or site.gps_lat,
        lng=lng or site.gps_lng,
        note=note.strip() if note else None,
        photo=save_upload(photo),
    )
    db.add(log)

    trip.status = TripStatus.COMPLETED.value
    trip.ended_at = datetime.utcnow()
    db.commit()
    db.refresh(trip)
    return _enrich_trip(trip, db)


# ---------- ADMIN: EVERYTHING ----------
@router.get("/trips/admin", response_model=List[TripOut])
def admin_trips(
    collector_id: Optional[int] = None,
    status: Optional[str] = None,
    limit: int = 100,
    admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    q = db.query(Trip)
    if collector_id:
        q = q.filter(Trip.collector_id == collector_id)
    if status:
        q = q.filter(Trip.status == status)
    rows = q.order_by(Trip.started_at.desc()).limit(min(limit, 500)).all()
    return [_enrich_trip(t, db) for t in rows]


@router.get("/trips/{trip_id}", response_model=TripOut)
def trip_detail(
    trip_id: int,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    trip = db.query(Trip).filter(Trip.id == trip_id).first()
    if not trip:
        raise HTTPException(404, "Trip not found")
    if user.role != UserRole.ADMIN.value and trip.collector_id != user.id:
        raise HTTPException(403, "Not allowed")
    return _enrich_trip(trip, db)


@router.get("/logs/admin", response_model=List[DumpLogOut])
def admin_dump_logs(
    limit: int = 200,
    admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    rows = (
        db.query(DumpLog)
        .order_by(DumpLog.dumped_at.desc())
        .limit(min(limit, 500))
        .all()
    )
    return [_enrich_dump(d) for d in rows]


@router.get("/summary")
def dump_summary(
    admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    total_trips = db.query(Trip).count()
    completed = db.query(Trip).filter(Trip.status == TripStatus.COMPLETED.value).count()
    total_dumps = db.query(DumpLog).count()
    sites = db.query(DumpSite).filter(DumpSite.is_active.is_(True)).count()
    return {
        "total_trips": total_trips,
        "completed_trips": completed,
        "active_trips": total_trips - completed,
        "total_dumps": total_dumps,
        "active_dump_sites": sites,
    }