"""브로커 API 자격증명 CRUD 및 연동 테스트 라우터."""
from __future__ import annotations

from fastapi import APIRouter, Depends, Response, status
from sqlalchemy.orm import Session

from app.core.deps import get_current_admin, get_db, get_vault
from app.core.security import SecurityVault
from app.models import AdminUser
from app.schemas.credential import (
    CredentialCreateRequest,
    CredentialOut,
    CredentialUpdateRequest,
    CredentialVerifyOut,
)
from app.services.credential_service import CredentialService

router = APIRouter(prefix="/api/credentials", tags=["credentials"])


@router.get("", response_model=list[CredentialOut])
def list_credentials(
    _: AdminUser = Depends(get_current_admin),
    db: Session = Depends(get_db),
    vault: SecurityVault = Depends(get_vault),
):
    return CredentialService(db, vault).list()


@router.post("", response_model=CredentialOut, status_code=status.HTTP_201_CREATED)
def create_credential(
    body: CredentialCreateRequest,
    _: AdminUser = Depends(get_current_admin),
    db: Session = Depends(get_db),
    vault: SecurityVault = Depends(get_vault),
):
    return CredentialService(db, vault).create(
        body.provider, body.label, body.app_key, body.app_secret
    )


@router.put("/{cred_id}", response_model=CredentialOut)
def update_credential(
    cred_id: int,
    body: CredentialUpdateRequest,
    _: AdminUser = Depends(get_current_admin),
    db: Session = Depends(get_db),
    vault: SecurityVault = Depends(get_vault),
):
    return CredentialService(db, vault).update(
        cred_id, label=body.label, app_key=body.app_key, app_secret=body.app_secret
    )


@router.delete("/{cred_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_credential(
    cred_id: int,
    _: AdminUser = Depends(get_current_admin),
    db: Session = Depends(get_db),
    vault: SecurityVault = Depends(get_vault),
):
    CredentialService(db, vault).delete(cred_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post("/{cred_id}/verify", response_model=CredentialVerifyOut)
def verify_credential(
    cred_id: int,
    _: AdminUser = Depends(get_current_admin),
    db: Session = Depends(get_db),
    vault: SecurityVault = Depends(get_vault),
):
    cred = CredentialService(db, vault).verify(cred_id)
    return CredentialVerifyOut(
        success=cred.last_verify_status == "SUCCESS",
        message=cred.last_verify_message,
        last_verify_status=cred.last_verify_status,
        last_verified_at=cred.last_verified_at,
    )
