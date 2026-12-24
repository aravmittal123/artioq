"""Keep syntax, postal existence and courier serviceability independent."""
from dataclasses import dataclass
from enum import StrEnum

from app.postal_directory import PIN_PATTERN, postal_exists
from app.tms import TMSError


class Check(StrEnum):
    YES = 'YES'
    NO = 'NO'
    UNKNOWN = 'UNKNOWN'


@dataclass(frozen=True)
class PINVerification:
    format_valid: Check
    postal_exists: Check = Check.UNKNOWN
    carrier_serviceable: Check = Check.UNKNOWN

    def address_issue(self, *, postal_required: bool) -> str | None:
        if self.format_valid != Check.YES:
            return 'address_missing'
        if self.postal_exists == Check.NO:
            return 'pincode_unknown'
        if postal_required and self.postal_exists == Check.UNKNOWN:
            return 'postal_unavailable'
        if self.carrier_serviceable == Check.UNKNOWN:
            return 'courier_unavailable'
        if self.carrier_serviceable == Check.NO:
            return 'pincode_unserviceable'
        return None


async def verify_pin(pincode: str | None, gateway, *, directory: str, max_age_days: int) -> PINVerification:
    if pincode is None:
        return PINVerification(Check.UNKNOWN)
    if not PIN_PATTERN.fullmatch(pincode):
        return PINVerification(Check.NO)
    try:
        exists = postal_exists(pincode, directory, max_age_days=max_age_days)
    except (OSError, ValueError):
        exists = None
    postal = Check.UNKNOWN if exists is None else Check.YES if exists else Check.NO
    if directory and postal != Check.YES:
        return PINVerification(Check.YES, postal)
    try:
        serviceable = await gateway.serviceable(pincode)
    except TMSError:
        return PINVerification(Check.YES, postal)
    return PINVerification(Check.YES, postal, Check.YES if serviceable else Check.NO)
