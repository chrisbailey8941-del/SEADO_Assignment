from datetime import date
from flask_sqlalchemy import SQLAlchemy

db = SQLAlchemy()


class User(db.Model):
    __tablename__ = "users"

    user_id = db.Column(db.Integer, primary_key=True)
    username = db.Column(db.String(50), unique=True, nullable=False)
    password_hash = db.Column(db.String(256), nullable=False)
    role = db.Column(db.String(20), nullable=False, default="user")  # 'user' or 'admin'

    requests = db.relationship("Request", backref="requester", lazy=True)
    actions_taken = db.relationship("Action", backref="admin_user", lazy=True)


class Request(db.Model):
    __tablename__ = "requests"

    request_id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey("users.user_id"), nullable=False)
    request_type = db.Column(db.String(30), nullable=False, default="Add Field")  # Add Field, Modify Options, Delete Field
    infoflex_module = db.Column(db.String(60), nullable=False)
    field_name = db.Column(db.String(120), nullable=False)
    field_type = db.Column(db.String(40), nullable=False)
    change_details = db.Column(db.Text, nullable=True)  # Options to add/change/remove, or deletion details
    reason = db.Column(db.Text, nullable=False)
    status = db.Column(db.String(30), nullable=False, default="Pending")
    date_logged = db.Column(db.String(20), nullable=False, default=lambda: date.today().isoformat())

    actions = db.relationship(
        "Action", backref="request", lazy=True, cascade="all, delete-orphan"
    )


class Action(db.Model):
    __tablename__ = "actions"

    action_id = db.Column(db.Integer, primary_key=True)
    request_id = db.Column(db.Integer, db.ForeignKey("requests.request_id"), nullable=False)
    admin_id = db.Column(db.Integer, db.ForeignKey("users.user_id"), nullable=False)
    action_type = db.Column(db.String(40), nullable=False)
    action_note = db.Column(db.Text, nullable=False)
    action_date = db.Column(db.String(20), nullable=False, default=lambda: date.today().isoformat())