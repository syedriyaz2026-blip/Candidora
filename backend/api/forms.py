from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select

from backend import models as m
from backend import schemas as s
from backend.db import get_db
from backend.forms_service import transition_is_allowed, validate_submission
from backend.hr_access import organization_id_for
from backend.security import audit, current_user, require_permission

router = APIRouter(prefix="/api/forms", tags=["Dynamic forms"])


def serialize(row):
    return {
        "id": row.id,
        "code": row.code,
        "name": row.name,
        "description": row.description,
        "fields": row.fields,
        "validations": row.validations,
        "transitions": row.transitions,
        "active": row.active,
    }


@router.get("")
def list_forms(user=Depends(require_permission("organizations.read")), db=Depends(get_db)):
    rows = db.scalars(
        select(m.FormDefinition)
        .where(m.FormDefinition.organization_id == organization_id_for(user))
        .order_by(m.FormDefinition.name)
    ).all()
    return {"items": [serialize(row) for row in rows]}


@router.put("")
def save_form(data: s.FormDefinitionInput, user=Depends(require_permission("organization.manage")), db=Depends(get_db)):
    organization_id = organization_id_for(user)
    row = db.scalar(
        select(m.FormDefinition).where(
            m.FormDefinition.organization_id == organization_id, m.FormDefinition.code == data.code
        )
    )
    if row is None:
        row = m.FormDefinition(organization_id=organization_id, code=data.code)
        db.add(row)
    for key, value in data.model_dump().items():
        setattr(row, key, value)
    audit(db, user.id, "forms.definition.saved", row.id, code=row.code)
    db.commit()
    db.refresh(row)
    return serialize(row)


@router.delete("/{form_id}")
def archive_form(form_id: str, user=Depends(require_permission("organization.manage")), db=Depends(get_db)):
    row = db.scalar(
        select(m.FormDefinition).where(
            m.FormDefinition.id == form_id, m.FormDefinition.organization_id == organization_id_for(user)
        )
    )
    if not row:
        raise HTTPException(404, "Form definition not found")
    row.active = False
    audit(db, user.id, "forms.definition.archived", row.id)
    db.commit()
    return {"id": row.id, "active": row.active}


def _form_or_404(form_id: str, user, db):
    row = db.scalar(
        select(m.FormDefinition).where(
            m.FormDefinition.id == form_id, m.FormDefinition.organization_id == organization_id_for(user)
        )
    )
    if not row:
        raise HTTPException(404, "Form definition not found")
    return row


@router.get("/{form_id}/fields")
def form_fields(form_id: str, user=Depends(require_permission("organization.manage")), db=Depends(get_db)):
    return {"form_id": form_id, "items": _form_or_404(form_id, user, db).fields or []}


@router.get("/{form_id}/validations")
def form_validations(form_id: str, user=Depends(require_permission("organization.manage")), db=Depends(get_db)):
    return {"form_id": form_id, "items": _form_or_404(form_id, user, db).validations or {}}


@router.get("/{form_id}/transitions")
def form_transitions(form_id: str, user=Depends(require_permission("organization.manage")), db=Depends(get_db)):
    return {"form_id": form_id, "items": _form_or_404(form_id, user, db).transitions or []}


@router.post("/{form_id}/submissions", status_code=201)
def submit_form(form_id: str, data: s.FormSubmissionInput, user=Depends(current_user), db=Depends(get_db)):
    form = db.scalar(
        select(m.FormDefinition).where(
            m.FormDefinition.id == form_id,
            m.FormDefinition.organization_id == organization_id_for(user),
            m.FormDefinition.active.is_(True),
        )
    )
    if not form:
        raise HTTPException(404, "Active form definition not found")
    try:
        validate_submission(form.fields, data.values)
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc
    row = m.FormSubmission(
        organization_id=organization_id_for(user), form_id=form.id, values=data.values, submitted_by=user.id
    )
    db.add(row)
    audit(db, user.id, "forms.submission.created", row.id, form_id=form.id)
    db.commit()
    db.refresh(row)
    return {"id": row.id, "form_id": row.form_id, "values": row.values, "status": row.status}


@router.get("/{form_id}/submissions")
def list_submissions(form_id: str, user=Depends(require_permission("organizations.read")), db=Depends(get_db)):
    form = db.scalar(
        select(m.FormDefinition).where(
            m.FormDefinition.id == form_id, m.FormDefinition.organization_id == organization_id_for(user)
        )
    )
    if not form:
        raise HTTPException(404, "Form definition not found")
    rows = db.scalars(
        select(m.FormSubmission).where(m.FormSubmission.form_id == form_id).order_by(m.FormSubmission.created_at.desc())
    ).all()
    return {
        "items": [
            {
                "id": x.id,
                "values": x.values,
                "status": x.status,
                "review_note": x.review_note,
                "submitted_by": x.submitted_by,
            }
            for x in rows
        ]
    }


@router.post("/submissions/{submission_id}/transition")
def transition_submission(
    submission_id: str,
    data: s.FormTransitionInput,
    user=Depends(require_permission("organization.manage")),
    db=Depends(get_db),
):
    row = db.scalar(
        select(m.FormSubmission).where(
            m.FormSubmission.id == submission_id, m.FormSubmission.organization_id == organization_id_for(user)
        )
    )
    if not row:
        raise HTTPException(404, "Form submission not found")
    form = db.get(m.FormDefinition, row.form_id)
    if not transition_is_allowed(form.transitions, data.transition):
        raise HTTPException(422, "Transition is not defined for this form")
    row.status, row.review_note = data.transition, data.note
    audit(db, user.id, "forms.submission.transitioned", row.id, transition=data.transition)
    db.commit()
    return {"id": row.id, "status": row.status, "review_note": row.review_note}
