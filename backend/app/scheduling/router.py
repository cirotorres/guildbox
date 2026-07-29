"""API administrativa da agenda interna."""

import uuid
from datetime import date, datetime
from typing import Annotated

from fastapi import APIRouter, Query, status

from app.api.deps import CurrentCompany, CurrentOwner, CurrentUser, DbSession
from app.scheduling import service
from app.scheduling.models import AppointmentStatus
from app.scheduling.schemas import (
    AppointmentCancel,
    AppointmentManualCreate,
    AppointmentOut,
    AvailabilityBlockCreate,
    AvailabilityBlockOut,
    AvailableSlot,
    ProfessionalAvailabilityUpdate,
    ProfessionalCreate,
    ProfessionalOut,
    ProfessionalServicesUpdate,
    ProfessionalUpdate,
    SchedulableServiceOut,
)

router = APIRouter()


@router.get("/services", response_model=list[SchedulableServiceOut])
def list_schedulable_services(
    db: DbSession,
    company: CurrentCompany,
    _user: CurrentUser,
) -> list[SchedulableServiceOut]:
    return service.list_schedulable_services(db, company)


@router.get("/professionals", response_model=list[ProfessionalOut])
def list_professionals(
    db: DbSession,
    company: CurrentCompany,
    _user: CurrentUser,
    include_inactive: bool = True,
) -> list[ProfessionalOut]:
    return service.list_professionals(
        db, company, include_inactive=include_inactive
    )


@router.post(
    "/professionals",
    response_model=ProfessionalOut,
    status_code=status.HTTP_201_CREATED,
)
def create_professional(
    data: ProfessionalCreate,
    db: DbSession,
    company: CurrentCompany,
    _owner: CurrentOwner,
) -> ProfessionalOut:
    return service.create_professional(db, company, data)


@router.patch("/professionals/{professional_id}", response_model=ProfessionalOut)
def update_professional(
    professional_id: uuid.UUID,
    data: ProfessionalUpdate,
    db: DbSession,
    company: CurrentCompany,
    _owner: CurrentOwner,
) -> ProfessionalOut:
    return service.update_professional(db, company, professional_id, data)


@router.put(
    "/professionals/{professional_id}/services",
    response_model=ProfessionalOut,
)
def replace_professional_services(
    professional_id: uuid.UUID,
    data: ProfessionalServicesUpdate,
    db: DbSession,
    company: CurrentCompany,
    _owner: CurrentOwner,
) -> ProfessionalOut:
    return service.replace_professional_services(
        db, company, professional_id, data
    )


@router.put(
    "/professionals/{professional_id}/availability",
    response_model=ProfessionalOut,
)
def replace_professional_availability(
    professional_id: uuid.UUID,
    data: ProfessionalAvailabilityUpdate,
    db: DbSession,
    company: CurrentCompany,
    _owner: CurrentOwner,
) -> ProfessionalOut:
    return service.replace_professional_availability(
        db, company, professional_id, data
    )


@router.get("/availability-blocks", response_model=list[AvailabilityBlockOut])
def list_availability_blocks(
    db: DbSession,
    company: CurrentCompany,
    _user: CurrentUser,
    professional_id: uuid.UUID | None = None,
    starts_from: datetime | None = None,
    ends_until: datetime | None = None,
) -> list[AvailabilityBlockOut]:
    return service.list_availability_blocks(
        db,
        company,
        professional_id=professional_id,
        starts_from=starts_from,
        ends_until=ends_until,
    )


@router.post(
    "/availability-blocks",
    response_model=AvailabilityBlockOut,
    status_code=status.HTTP_201_CREATED,
)
def create_availability_block(
    data: AvailabilityBlockCreate,
    db: DbSession,
    company: CurrentCompany,
    _owner: CurrentOwner,
) -> AvailabilityBlockOut:
    return service.create_availability_block(db, company, data)


@router.delete(
    "/availability-blocks/{block_id}",
    status_code=status.HTTP_204_NO_CONTENT,
)
def delete_availability_block(
    block_id: uuid.UUID,
    db: DbSession,
    company: CurrentCompany,
    _owner: CurrentOwner,
) -> None:
    service.delete_availability_block(db, company, block_id)


@router.get("/slots", response_model=list[AvailableSlot])
def list_slots(
    service_id: uuid.UUID,
    target_date: date,
    db: DbSession,
    company: CurrentCompany,
    _user: CurrentUser,
    professional_id: uuid.UUID | None = None,
    limit: Annotated[int, Query(ge=1, le=100)] = 50,
) -> list[AvailableSlot]:
    return service.list_available_slots(
        db,
        company,
        service_id,
        target_date,
        professional_id=professional_id,
        limit=limit,
    )


@router.get("/appointments", response_model=list[AppointmentOut])
def list_appointments(
    db: DbSession,
    company: CurrentCompany,
    _user: CurrentUser,
    starts_from: datetime | None = None,
    starts_until: datetime | None = None,
    professional_id: uuid.UUID | None = None,
    appointment_status: Annotated[
        AppointmentStatus | None, Query(alias="status")
    ] = None,
) -> list[AppointmentOut]:
    return service.list_appointments(
        db,
        company,
        starts_from=starts_from,
        starts_until=starts_until,
        professional_id=professional_id,
        status=appointment_status,
    )


@router.post(
    "/appointments",
    response_model=AppointmentOut,
    status_code=status.HTTP_201_CREATED,
)
def create_manual_appointment(
    data: AppointmentManualCreate,
    db: DbSession,
    company: CurrentCompany,
    user: CurrentUser,
) -> AppointmentOut:
    return service.create_manual_appointment(db, company, user, data)


@router.get("/appointments/{appointment_id}", response_model=AppointmentOut)
def get_appointment(
    appointment_id: uuid.UUID,
    db: DbSession,
    company: CurrentCompany,
    _user: CurrentUser,
) -> AppointmentOut:
    return service.get_appointment(db, company, appointment_id)


@router.post(
    "/appointments/{appointment_id}/cancel",
    response_model=AppointmentOut,
)
def cancel_appointment(
    appointment_id: uuid.UUID,
    data: AppointmentCancel,
    db: DbSession,
    company: CurrentCompany,
    user: CurrentUser,
) -> AppointmentOut:
    return service.cancel_appointment(
        db, company, user, appointment_id, data
    )


@router.delete(
    "/appointments/{appointment_id}",
    status_code=status.HTTP_204_NO_CONTENT,
)
def delete_appointment(
    appointment_id: uuid.UUID,
    db: DbSession,
    company: CurrentCompany,
    _owner: CurrentOwner,
) -> None:
    service.delete_appointment(db, company, appointment_id)
