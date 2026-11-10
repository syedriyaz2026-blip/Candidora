"""Explicit, development-only illustrative dataset. No external submissions or emails."""

import secrets
from datetime import timedelta
from uuid import uuid4

from sqlalchemy import select

from backend import models as m
from backend.config import ROOT, settings
from backend.db import SessionLocal
from backend.rbac import assign_role_to_user, init_rbac
from backend.schemas import DEFAULT_WEIGHTS, JobInput, ProfileInput, RoleConfig, SourceConfig
from backend.security import encrypt, password_hasher
from backend.service_catalogue import seed_service_catalogue
from backend.services import create_application, event, import_job, match_job, prepare_application
from scheduler.service import next_occurrence

DEMO_CANDIDATE_EMAIL = "demo@example.com"
DEMO_CANDIDATE_PASSWORD = "candidate1234"
DEMO_AGENCY_EMAIL = "agency@example.com"
DEMO_AGENCY_PASSWORD = "agency1234"


def seed():
    if settings().app_env == "production":
        raise SystemExit("Demo seed is disabled in production")
    with SessionLocal() as db:
        init_rbac(db)
        seed_service_catalogue(db)
        existing = db.scalar(select(m.User).where(m.User.email == DEMO_CANDIDATE_EMAIL))
        if existing:
            # Local-only convenience: make the documented demo credentials stable
            # without touching any production environment (seeding is blocked above).
            existing.password_hash = password_hasher.hash(DEMO_CANDIDATE_PASSWORD)
            agency_user = db.scalar(select(m.User).where(m.User.email == DEMO_AGENCY_EMAIL))
            if not agency_user:
                agency_user = m.User(
                    email=DEMO_AGENCY_EMAIL,
                    name="Candidora Demo Agency",
                    account_type="agency",
                    agency_status="PENDING",
                    password_hash=password_hasher.hash(DEMO_AGENCY_PASSWORD),
                )
                db.add(agency_user)
                db.flush()
                assign_role_to_user(db, agency_user.id, "agency_user", is_primary=True)
            else:
                agency_user.password_hash = password_hasher.hash(DEMO_AGENCY_PASSWORD)
                agency_user.account_type = "agency"
                agency_user.agency_status = "VERIFIED"
            demo_setting = db.scalar(
                select(m.SystemSetting).where(m.SystemSetting.user_id == existing.id, m.SystemSetting.key == "demo")
            )
            if not demo_setting:
                db.add(m.SystemSetting(user_id=existing.id, key="demo", value={"enabled": True}))
            agency = db.scalar(select(m.Agency).where(m.Agency.owner_user_id == agency_user.id))
            if not agency:
                agency = m.Agency(
                    owner_user_id=agency_user.id,
                    name="Candidora Demo Agency",
                    description="Illustrative local agency workspace.",
                    status="VERIFIED",
                    contact_email=DEMO_AGENCY_EMAIL,
                )
                db.add(agency)
                db.flush()
            if not db.scalar(
                select(m.AgencyMember).where(
                    m.AgencyMember.agency_id == agency.id, m.AgencyMember.user_id == agency_user.id
                )
            ):
                db.add(
                    m.AgencyMember(agency_id=agency.id, user_id=agency_user.id, role="OWNER", role_id=None, active=True)
                )
            db.commit()
            credentials = ROOT / ".runtime/demo-login.txt"
            credentials.parent.mkdir(exist_ok=True)
            credentials.write_text(
                f"Candidate email: {DEMO_CANDIDATE_EMAIL}\nCandidate password: {DEMO_CANDIDATE_PASSWORD}\n\nAgency email: {DEMO_AGENCY_EMAIL}\nAgency password: {DEMO_AGENCY_PASSWORD}\nDemo only; local development credentials.\n",
                encoding="utf-8",
            )
            print("Demo credentials refreshed and agency workspace ensured.")
            return
        user = m.User(
            # The demo dataset is a candidate workspace. Administrative
            # access must be granted to an explicitly authorized account,
            # never implicitly through the candidate fixture.
            email=DEMO_CANDIDATE_EMAIL,
            name="Alex Morgan",
            password_hash=password_hasher.hash(DEMO_CANDIDATE_PASSWORD),
            is_admin=False,
        )
        db.add(user)
        db.flush()
        assign_role_to_user(db, user.id, "candidate", is_primary=True)
        agency_user = m.User(
            email=DEMO_AGENCY_EMAIL,
            name="Candidora Demo Agency",
            account_type="agency",
            agency_status="VERIFIED",
            password_hash=password_hasher.hash(DEMO_AGENCY_PASSWORD),
        )
        db.add(agency_user)
        db.flush()
        assign_role_to_user(db, agency_user.id, "agency_user", is_primary=True)
        agency = m.Agency(
            owner_user_id=agency_user.id,
            name="Candidora Demo Agency",
            description="Illustrative local agency workspace.",
            status="VERIFIED",
            contact_email=DEMO_AGENCY_EMAIL,
        )
        db.add(agency)
        db.flush()
        db.add(m.AgencyMember(agency_id=agency.id, user_id=agency_user.id, role="OWNER", role_id=None, active=True))
        second = m.User(
            email="casey@example.com",
            name="Casey Rivera",
            password_hash=password_hasher.hash(secrets.token_urlsafe(24)),
        )
        db.add(second)
        db.flush()
        db.add(
            m.Profile(
                user_id=second.id, data=ProfileInput(full_name=second.name, email=second.email).model_dump(mode="json")
            )
        )
        db.add(m.MatchingConfig(user_id=second.id, weights=DEFAULT_WEIGHTS))
        profile = ProfileInput(
            full_name=user.name,
            email=user.email,
            phone="+1 202-555-0142",
            location="Bangalore",
            experience=4,
            skills=["Python", "FastAPI", "SQL", "Docker", "AWS", "React", "TypeScript"],
            primary_skills=["Python", "FastAPI"],
            preferred_locations=["Bangalore", "Remote"],
            work_mode="Hybrid",
            education="Bachelor of Computer Science",
            summary="Backend engineer building thoughtful, reliable products. Illustrative demo profile.",
        )
        db.add(m.Profile(user_id=user.id, data=profile.model_dump(mode="json")))
        db.add(m.MatchingConfig(user_id=user.id, weights=DEFAULT_WEIGHTS))
        db.add(m.SystemSetting(user_id=user.id, key="demo", value={"enabled": True}))
        sources = []
        for name, adapter in [
            ("Demo imports", "manual"),
            ("LinkedIn", "linkedin"),
            ("Naukri", "naukri"),
            ("Greenhouse boards", "greenhouse"),
            ("Lever boards", "lever"),
        ]:
            source = m.Source(
                user_id=user.id,
                name=name,
                adapter=adapter,
                enabled=adapter == "manual",
                status="MANUAL" if adapter not in {"greenhouse", "lever"} else "UNTESTED",
                config=SourceConfig().model_dump(),
            )
            db.add(source)
            sources.append(source)
        db.flush()
        resumes = []
        directory = settings().storage_path
        directory.mkdir(parents=True, exist_ok=True)
        for index, name in enumerate(["Backend Engineer", "Full Stack Developer", "AI Engineer"]):
            text = "Alex Morgan\ndemo@example.com\n4 years of experience in Python, FastAPI, SQL, Docker, AWS, React and TypeScript.\nEducation\nBachelor of Computer Science\nProjects\nIllustrative demo projects."
            from backend.resume_parser import parse_resume

            parsed = parse_resume(text.encode(), ".txt")
            parsed["review_required"] = False
            key = uuid4().hex
            (directory / key).write_text(encrypt(text.encode()), encoding="ascii")
            resume = m.Resume(
                user_id=user.id,
                name=name,
                filename=name.replace(" ", "_") + ".txt",
                storage_key=key,
                parsed=parsed,
                is_default=index == 0,
            )
            db.add(resume)
            resumes.append(resume)
        db.flush()
        roles = []
        for index, (name, skills, keywords) in enumerate(
            [
                ("Python Backend Developer", ["Python", "FastAPI", "SQL", "AWS"], ["Python", "FastAPI"]),
                ("Full Stack Developer", ["React", "TypeScript", "Python"], ["React", "TypeScript"]),
                ("AI Engineer", ["Python", "PyTorch", "LLM"], ["Python", "LLM"]),
            ]
        ):
            role = m.Role(
                user_id=user.id,
                name=name,
                enabled=index != 2,
                resume_id=resumes[index].id,
                config=RoleConfig(
                    required_skills=skills,
                    keywords=keywords,
                    locations=["Bangalore", "Remote"],
                    source_ids=[sources[0].id],
                    minimum_match=65,
                    application_mode="semi",
                ).model_dump(),
            )
            db.add(role)
            roles.append(role)
        db.flush()
        for role in roles:
            db.add(
                m.Schedule(
                    user_id=user.id,
                    role_id=role.id,
                    enabled=False,
                    hour=8,
                    minute=0,
                    timezone="Asia/Kolkata",
                    next_run=next_occurrence(8, 0, "Asia/Kolkata"),
                )
            )
        companies = [
            "Northstar Labs",
            "Linear Grove",
            "Vela Systems",
            "Meridian Cloud",
            "Arcwell",
            "Folio Works",
            "Bloombyte",
            "Forma Studio",
        ]
        titles = [
            "Senior Python Developer",
            "Backend Engineer",
            "Full Stack Engineer",
            "Python Platform Engineer",
            "AI Product Engineer",
            "Software Engineer, APIs",
            "React & Python Developer",
            "Data Platform Engineer",
        ]
        jobs = []
        for index in range(28):
            company = companies[index % len(companies)]
            skills = (
                ["Python", "FastAPI", "SQL", "Docker", "AWS"]
                if index % 3 == 0
                else ["Python", "React", "TypeScript"]
                if index % 3 == 1
                else ["Python", "PyTorch", "LLM", "Docker"]
            )
            payload = JobInput(
                title=titles[index % len(titles)],
                company=company,
                location="Bangalore" if index % 3 else "Remote",
                source_id=sources[0].id,
                external_id=f"demo-{index}",
                url=f"https://example.com/illustrative-jobs/{index}",
                description=f"DEMO DATA — this is an illustrative opportunity, not a real opening.\n\nAbout the role\nJoin {company} to build reliable products used by thoughtful teams. You will design APIs, collaborate across engineering, and improve how our platform grows.\n\nWhat you will work on\nDevelop services using {', '.join(skills)}. Own features from discovery through deployment. Write tests and help teammates grow.\n\nWhat you bring\n3+ years of experience, clear communication, and curiosity about better ways to build software.",
                skills=skills,
                experience_min=3,
                salary_min=1600000 + index * 30000,
                salary_max=2600000 + index * 30000,
                work_mode="Remote" if index % 3 == 0 else "Hybrid",
                employment_type="Full Time",
            )
            job, _ = import_job(db, user.id, payload)
            job.details = {**job.details, "is_demo": True}
            job.created_at = m.utcnow() - timedelta(days=index % 7, hours=index % 5)
            jobs.append(job)
            for role in roles:
                match_job(db, user.id, job, role)
        for index, job in enumerate(jobs[:12]):
            app = create_application(db, user.id, job.id, roles[index % 2].id)
            if index < 5:
                prepare_application(db, app)
            else:
                status = "INTERVIEW" if index in {7, 9} else "APPLIED"
                app.applied_at = m.utcnow() - timedelta(days=index % 7)
                app.evidence = "ILLUSTRATIVE SEED RECORD: no real application was submitted."
                event(db, app, status, "Demo history only. No external submission or recruiter response occurred.")
        for index, role in enumerate(roles[:2]):
            db.add(
                m.Run(
                    user_id=user.id,
                    role_id=role.id,
                    status="COMPLETED",
                    started_at=m.utcnow() - timedelta(hours=2),
                    ended_at=m.utcnow() - timedelta(hours=2, minutes=-1),
                    counters={"found": 28, "matched": 12 - index, "applications": 0, "emails": 0, "errors": 0},
                    logs=[
                        {
                            "time": m.utcnow().isoformat(),
                            "source": "Demo imports",
                            "message": "Illustrative run history. No provider was contacted.",
                        }
                    ],
                )
            )
        db.add(
            m.Run(
                user_id=user.id,
                role_id=roles[2].id,
                status="ACTION_REQUIRED",
                counters={"errors": 1},
                logs=[
                    {"time": m.utcnow().isoformat(), "message": "Demo failure scenario: role needs an enabled source."}
                ],
            )
        )
        for name, company in [
            ("Jordan Lee", companies[0]),
            ("Taylor Blake", companies[1]),
            ("Morgan Reed", companies[2]),
        ]:
            db.add(
                m.Contact(
                    user_id=user.id,
                    name=name,
                    company=company,
                    email=name.split()[0].lower() + "@example.com",
                    designation="Talent Partner",
                    source="Illustrative demo contact. Not authorized for real outreach.",
                    consent=False,
                )
            )
        for name, subject, body in [
            (
                "A thoughtful introduction",
                "Interested in {{job_title}} at {{company}}",
                "Hi {{recruiter_name}},\n\nI’m {{candidate_name}}, with {{experience}} years working with {{skills}}. Your {{job_title}} opportunity caught my attention. I’d welcome a conversation about how I could contribute.\n\nThank you for your time,\n{{candidate_name}}",
            ),
            (
                "Application follow-up",
                "Following up — {{job_title}}",
                "Hi {{recruiter_name}},\n\nI wanted to follow up on my application for {{job_title}}. I remain interested in the team at {{company}} and would be happy to provide any additional details.\n\nBest,\n{{candidate_name}}",
            ),
        ]:
            db.add(m.EmailTemplate(user_id=user.id, name=name, subject=subject, body=body))
        db.add(
            m.Answer(
                user_id=user.id,
                question="How many years of experience do you have?",
                answer="4 years",
                category="Experience",
            )
        )
        db.add(
            m.Answer(user_id=user.id, question="What is your notice period?", answer="30 days", category="Availability")
        )
        db.add(
            m.Notification(
                user_id=user.id,
                title="Welcome to your demo workspace",
                body="All seeded jobs, people, and outcomes are illustrative. Create a new account for your real search.",
                href="/dashboard",
            )
        )
        db.commit()
        credentials = ROOT / ".runtime/demo-login.txt"
        credentials.parent.mkdir(exist_ok=True)
        credentials.write_text(
            f"Candidate email: {DEMO_CANDIDATE_EMAIL}\nCandidate password: {DEMO_CANDIDATE_PASSWORD}\n\nAgency email: {DEMO_AGENCY_EMAIL}\nAgency password: {DEMO_AGENCY_PASSWORD}\nDemo only; local development credentials.\n",
            encoding="utf-8",
        )
        print("Demo seeded. Local login credentials: .runtime/demo-login.txt (not printed).")


if __name__ == "__main__":
    seed()
