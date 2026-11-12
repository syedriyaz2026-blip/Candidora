"""Business calculations shared by agency and company API routers."""

from sqlalchemy import select

from backend import models as m


def fee_for_submission(db, submission):
    share = db.scalar(
        select(m.AgencyJobShare).where(
            m.AgencyJobShare.job_id == submission.job_id,
            m.AgencyJobShare.agency_id == submission.agency_id,
        )
    )
    contract = db.get(m.ClientContract, share.contract_id) if share else None
    offer = db.scalar(select(m.Offer).where(m.Offer.application_id == submission.application_id))
    if not contract:
        return None, None, 90
    if contract.fee_type == "FIXED":
        return contract.fixed_placement_fee, contract.currency, contract.replacement_period_days
    if contract.fee_type == "PERCENTAGE" and contract.fee_percentage is not None and offer and offer.salary is not None:
        return (
            round(offer.salary * contract.fee_percentage / 100, 2),
            contract.currency,
            contract.replacement_period_days,
        )
    return None, contract.currency, contract.replacement_period_days
