"""Tenant-owned restrictions for supported recovery actions."""
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, ConfigDict, Field, model_validator
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db import get_db
from app.models import Brand, Shipment, User
from app.security import current_user, require_membership

Language = Literal['en', 'hi', 'hinglish', 'ta']
Action = Literal['reattempt', 'address', 'payment-mode', 'rto']


class BrandPolicy(BaseModel):
    model_config = ConfigDict(extra='forbid')
    version: int = Field(default=0, ge=0)
    default_language: Language = 'en'
    languages: frozenset[Language] = frozenset(('en', 'hi', 'hinglish', 'ta'))
    actions: frozenset[Action] = frozenset(('reattempt', 'address', 'payment-mode', 'rto'))
    allow_voice: bool = False
    tone: Literal['professional', 'concise'] = 'professional'

    @model_validator(mode='after')
    def validate_language(self):
        if self.default_language not in self.languages:
            raise ValueError('Default language must be allowed')
        return self

    def language(self, detected):
        return detected if detected in self.languages else self.default_language


def shipment_policy(db, tenant_id, shipment_id):
    brand = db.scalar(select(Brand).join(Shipment, Shipment.brand_id == Brand.id).where(
        Shipment.id == shipment_id, Shipment.tenant_id == tenant_id, Brand.tenant_id == tenant_id,
    ))
    return BrandPolicy.model_validate(brand.policy) if brand else BrandPolicy()


router = APIRouter(prefix='/api/v1/tenants/{tenant_id}/brands')


@router.post('/{brand_id}/policy', response_model=BrandPolicy)
def update_policy(tenant_id: str, brand_id: str, policy: BrandPolicy,
                  user: User = Depends(current_user), db: Session = Depends(get_db)):
    # A guest can only belong to their own synthetic workspace.
    require_membership(tenant_id, user, db, roles=('admin', 'guest'))
    brand = db.scalar(select(Brand).where(
        Brand.id == brand_id, Brand.tenant_id == tenant_id,
    ).with_for_update())
    if brand is None:
        raise HTTPException(404, 'Brand not found')
    current = BrandPolicy.model_validate(brand.policy)
    if current.version != policy.version:
        raise HTTPException(409, 'Brand policy has changed')
    updated = policy.model_copy(update={'version': current.version + 1})
    brand.policy = updated.model_dump(mode='json')
    db.commit()
    return updated
