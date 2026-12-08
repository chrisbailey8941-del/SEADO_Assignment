import os
import secrets
from flask import Flask, render_template, request, redirect, url_for, session, abort
from werkzeug.security import check_password_hash
from models import db, User, Request, Action
from sample_data import load_sample_data

app = Flask(__name__)
app.secret_key = os.environ.get("SECRET_KEY") or secrets.token_hex(32)
app.config["SQLALCHEMY_DATABASE_URI"] = "sqlite:///infoflex_requests.db"
app.config["SQLALCHEMY_TRACK_MODIFICATIONS"] = False

app.config["SESSION_COOKIE_HTTPONLY"] = True
app.config["SESSION_COOKIE_SAMESITE"] = "Lax"

db.init_app(app)

VALID_REQUEST_TYPES = ("Add Field", "Modify Options", "Delete Field")


def get_user():
    uid = session.get("user_id")
    return db.session.get(User, uid) if uid else None


@app.after_request
def add_security_headers(response):
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["X-Frame-Options"] = "DENY"
    response.headers["Content-Security-Policy"] = "default-src 'self'; style-src 'self' 'unsafe-inline';"
    return response


@app.route("/login", methods=["GET", "POST"])
def login():
    error = ""
    if request.method == "POST":
        user = User.query.filter_by(username=request.form.get("username", "").strip()).first()
        if user and check_password_hash(user.password_hash, request.form.get("password", "")):
            session.clear()
            session["user_id"] = user.user_id
            return redirect(url_for("index"))
        error = "Wrong username or password."

    return render_template("login.html", error=error)


@app.route("/logout")
def logout():
    session.clear()
    return redirect(url_for("login"))


@app.route("/", methods=["GET", "POST"])
def index():
    user = get_user()
    if not user:
        return redirect(url_for("login"))

    msg = ""

    if request.method == "POST":
        action = request.form.get("action")

        if action == "new_request":
            req_type = request.form.get("request_type", "").strip()
            module = request.form.get("infoflex_module", "").strip()
            field_name = request.form.get("field_name", "").strip()
            field_type = request.form.get("field_type", "").strip()
            change_details = request.form.get("change_details", "").strip()
            reason = request.form.get("reason", "").strip()

            if req_type not in VALID_REQUEST_TYPES or not module or not field_name or not field_type or not reason:
                msg = "Request type, module, field name, field type, and reason are required."
            else:
                db.session.add(Request(
                    user_id=user.user_id,
                    request_type=req_type,
                    infoflex_module=module,
                    field_name=field_name,
                    field_type=field_type,
                    change_details=change_details,
                    reason=reason,
                    status="Pending",
                ))
                db.session.commit()
                msg = f"Logged '{req_type}' request for '{field_name}'."

        elif action == "edit_request":
            req_id = request.form.get("request_id", type=int)
            req_obj = db.session.get(Request, req_id) or abort(404)
            if user.role != "admin" and req_obj.user_id != user.user_id:
                abort(403)
            req_type = request.form.get("request_type", req_obj.request_type).strip()
            field_name = request.form.get("field_name", "").strip()
            change_details = request.form.get("change_details", "").strip()
            reason = request.form.get("reason", "").strip()
            if req_type not in VALID_REQUEST_TYPES or not field_name or not reason:
                msg = "Valid request type, field name, and reason are required."
            else:
                req_obj.request_type = req_type
                req_obj.field_name = field_name
                req_obj.change_details = change_details
                req_obj.reason = reason
                db.session.commit()
                msg = f"Updated request #{req_obj.request_id}."

        elif action == "add_action":
            if user.role != "admin":
                abort(403)
            req_id = request.form.get("request_id", type=int)
            req_obj = db.session.get(Request, req_id) or abort(404)
            action_type = request.form.get("action_type", "").strip()
            action_note = request.form.get("action_note", "").strip()

            if action_type not in ("In Progress", "Completed", "Rejected") or not action_note:
                msg = "Valid action status and note are required."
            else:
                db.session.add(Action(
                    request_id=req_obj.request_id,
                    admin_id=user.user_id,
                    action_type=action_type,
                    action_note=action_note,
                ))
                req_obj.status = action_type
                db.session.commit()
                msg = f"Action logged on request #{req_obj.request_id} ({action_type})."

        elif action == "delete_request":
            if user.role != "admin":
                abort(403)
            req_id = request.form.get("request_id", type=int)
            req_obj = db.session.get(Request, req_id) or abort(404)
            db.session.delete(req_obj)
            db.session.commit()
            msg = f"Deleted request #{req_id}."

    q = request.args.get("q", "").strip()
    status_filter = request.args.get("status", "").strip()
    type_filter = request.args.get("request_type", "").strip()

    query = Request.query
    if status_filter:
        query = query.filter_by(status=status_filter)
    if type_filter:
        query = query.filter_by(request_type=type_filter)
    if q:
        query = query.filter(
            db.or_(
                Request.infoflex_module.contains(q),
                Request.field_name.contains(q),
                Request.change_details.contains(q),
                Request.reason.contains(q),
            )
        )
    requests_list = query.order_by(Request.request_id.desc()).all()

    selected_id = request.args.get("view_id", type=int)
    selected_req = db.session.get(Request, selected_id) if selected_id else None

    return render_template(
        "index.html",
        user=user,
        msg=msg,
        q=q,
        status_filter=status_filter,
        type_filter=type_filter,
        requests_list=requests_list,
        selected_req=selected_req,
    )


@app.errorhandler(403)
def forbidden(error):
    return "<h1>403 Forbidden</h1><p>Admin access required for this action.</p>", 403


@app.errorhandler(404)
def not_found(error):
    return "<h1>404 Not Found</h1><p>The requested record could not be found.</p>", 404


with app.app_context():
    db.create_all()
    load_sample_data()


if __name__ == "__main__":
    app.run()