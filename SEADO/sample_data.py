from werkzeug.security import generate_password_hash
from models import db, User, Request, Action


def load_sample_data():
    if User.query.first() is not None:
        return

    admin = User(
        username="admin_infoflex",
        password_hash=generate_password_hash("AdminPass2026!"),
        role="admin",
    )
    analyst = User(
        username="analyst_user",
        password_hash=generate_password_hash("AnalystPass2026!"),
        role="user",
    )
    db.session.add_all([admin, analyst])
    db.session.flush()

    req1 = Request(
        user_id=analyst.user_id,
        request_type="Add Field",
        infoflex_module="MDT Summary",
        field_name="Pre-Treatment Performance Status Date",
        field_type="Date",
        change_details="New date field on Lung & Colorectal MDT summary screen.",
        reason="Needed to validate COSD CR0510 date before decision to treat.",
        status="Completed",
        date_logged="2026-11-18",
    )
    req2 = Request(
        user_id=analyst.user_id,
        request_type="Modify Options",
        infoflex_module="Colorectal Treatment",
        field_name="Surgical Approach",
        field_type="Dropdown",
        change_details="Add option: 'Robotic-assisted'; deprecate 'Laparoscopic - Hand Assisted'.",
        reason="Align dropdown options with current surgical practice and NBOCA coding.",
        status="In Progress",
        date_logged="2026-11-22",
    )
    req3 = Request(
        user_id=analyst.user_id,
        request_type="Delete Field",
        infoflex_module="Patient Admin",
        field_name="Legacy Trust Code (2018)",
        field_type="Free Text",
        change_details="Remove obsolete legacy field from active data entry form.",
        reason="Superseded by standard organisation coding; causing confusion for new staff.",
        status="Pending",
        date_logged="2026-11-26",
    )
    db.session.add_all([req1, req2, req3])
    db.session.flush()

    db.session.add_all([
        Action(
            request_id=req1.request_id,
            admin_id=admin.user_id,
            action_type="Completed",
            action_note="Field added to MDT Summary screen and linked to COSD export.",
            action_date="2026-11-20",
        ),
        Action(
            request_id=req2.request_id,
            admin_id=admin.user_id,
            action_type="In Progress",
            action_note="Updated dropdown list in Infoflex test environment; awaiting lead sign-off.",
            action_date="2026-11-24",
        ),
    ])

    db.session.commit()