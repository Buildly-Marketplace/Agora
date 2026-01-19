"""
Agora Admin Backend Service

Handles:
- User authentication and organization management
- Meeting scheduling and management
- Google Calendar integration
- Branding customization
- Participant invitations
"""

import os
import json
import uuid
import hashlib
import secrets
from datetime import datetime, timedelta
from functools import wraps
from typing import Dict, List, Optional, Any

from flask import Flask, request, jsonify, redirect, session, url_for
from flask_cors import CORS
from flask_sqlalchemy import SQLAlchemy
from google.oauth2.credentials import Credentials
from google_auth_oauthlib.flow import Flow
from googleapiclient.discovery import build
from googleapiclient.errors import HttpError
import requests

# -----------------------------
# CONFIGURATION
# -----------------------------

app = Flask(__name__)
app.secret_key = os.environ.get("SECRET_KEY", secrets.token_hex(32))

# Enable CORS for frontend
CORS(app, supports_credentials=True, origins=["http://localhost:3000", "http://localhost:8080"])

# Database configuration
app.config['SQLALCHEMY_DATABASE_URI'] = os.environ.get(
    'DATABASE_URL', 
    'sqlite:///agora.db'
)
app.config['SQLALCHEMY_TRACK_MODIFICATIONS'] = False

db = SQLAlchemy(app)

# Google OAuth configuration
GOOGLE_CLIENT_ID = os.environ.get("GOOGLE_CLIENT_ID", "")
GOOGLE_CLIENT_SECRET = os.environ.get("GOOGLE_CLIENT_SECRET", "")
GOOGLE_REDIRECT_URI = os.environ.get("GOOGLE_REDIRECT_URI", "http://localhost:5000/auth/google/callback")

# Jitsi configuration
JITSI_DOMAIN = os.environ.get("JITSI_DOMAIN", "localhost")
JITSI_APP_ID = os.environ.get("JITSI_APP_ID", "agora")

# Service URLs
TRANSCRIPTION_URL = os.environ.get("TRANSCRIPTION_URL", "http://transcription:9000")
AI_GATEWAY_URL = os.environ.get("AI_GATEWAY_URL", "http://ai-gateway:9100")

# -----------------------------
# DATABASE MODELS
# -----------------------------

class Organization(db.Model):
    """Organization/tenant for multi-tenant support"""
    id = db.Column(db.String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    name = db.Column(db.String(255), nullable=False)
    slug = db.Column(db.String(100), unique=True, nullable=False)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    
    # Branding settings
    logo_url = db.Column(db.String(500), default="")
    primary_color = db.Column(db.String(7), default="#6366f1")  # Indigo
    secondary_color = db.Column(db.String(7), default="#8b5cf6")  # Purple
    accent_color = db.Column(db.String(7), default="#06b6d4")  # Cyan
    brand_name = db.Column(db.String(100), default="Buildly")
    favicon_url = db.Column(db.String(500), default="")
    
    # Settings
    settings = db.Column(db.JSON, default=dict)
    
    users = db.relationship('User', backref='organization', lazy=True)
    meetings = db.relationship('Meeting', backref='organization', lazy=True)


class User(db.Model):
    """User account"""
    id = db.Column(db.String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    email = db.Column(db.String(255), unique=True, nullable=False)
    name = db.Column(db.String(255), nullable=False)
    password_hash = db.Column(db.String(255))
    avatar_url = db.Column(db.String(500), default="")
    role = db.Column(db.String(50), default="member")  # admin, member
    
    organization_id = db.Column(db.String(36), db.ForeignKey('organization.id'))
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    last_login = db.Column(db.DateTime)
    
    # Google Calendar integration
    google_credentials = db.Column(db.JSON)
    google_calendar_id = db.Column(db.String(255))
    
    meetings = db.relationship('Meeting', backref='host', lazy=True)


class Meeting(db.Model):
    """Scheduled meeting"""
    id = db.Column(db.String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    title = db.Column(db.String(255), nullable=False)
    description = db.Column(db.Text)
    room_name = db.Column(db.String(100), unique=True, nullable=False)
    
    scheduled_start = db.Column(db.DateTime, nullable=False)
    scheduled_end = db.Column(db.DateTime, nullable=False)
    timezone = db.Column(db.String(50), default="UTC")
    
    # Meeting settings
    password = db.Column(db.String(100))
    waiting_room = db.Column(db.Boolean, default=False)
    recording_enabled = db.Column(db.Boolean, default=False)
    transcription_enabled = db.Column(db.Boolean, default=True)
    translation_languages = db.Column(db.JSON, default=list)  # ["es", "fr"]
    
    # Status
    status = db.Column(db.String(20), default="scheduled")  # scheduled, active, ended, cancelled
    actual_start = db.Column(db.DateTime)
    actual_end = db.Column(db.DateTime)
    
    # Google Calendar
    google_event_id = db.Column(db.String(255))
    
    # Foreign keys
    organization_id = db.Column(db.String(36), db.ForeignKey('organization.id'))
    host_id = db.Column(db.String(36), db.ForeignKey('user.id'))
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    
    participants = db.relationship('MeetingParticipant', backref='meeting', lazy=True)


class MeetingParticipant(db.Model):
    """Meeting participant/invitee"""
    id = db.Column(db.String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    meeting_id = db.Column(db.String(36), db.ForeignKey('meeting.id'), nullable=False)
    
    email = db.Column(db.String(255), nullable=False)
    name = db.Column(db.String(255))
    role = db.Column(db.String(20), default="attendee")  # host, co-host, attendee
    
    # RSVP status
    status = db.Column(db.String(20), default="pending")  # pending, accepted, declined, tentative
    
    # Attendance tracking
    joined_at = db.Column(db.DateTime)
    left_at = db.Column(db.DateTime)
    
    created_at = db.Column(db.DateTime, default=datetime.utcnow)


# -----------------------------
# AUTHENTICATION HELPERS
# -----------------------------

def hash_password(password: str) -> str:
    """Hash password with salt"""
    salt = secrets.token_hex(16)
    hash_obj = hashlib.pbkdf2_hmac('sha256', password.encode(), salt.encode(), 100000)
    return f"{salt}:{hash_obj.hex()}"


def verify_password(password: str, password_hash: str) -> bool:
    """Verify password against hash"""
    try:
        salt, hash_value = password_hash.split(':')
        hash_obj = hashlib.pbkdf2_hmac('sha256', password.encode(), salt.encode(), 100000)
        return hash_obj.hex() == hash_value
    except:
        return False


def get_current_user() -> Optional[User]:
    """Get current authenticated user from session"""
    user_id = session.get('user_id')
    if user_id:
        return User.query.get(user_id)
    return None


def require_auth(f):
    """Decorator to require authentication"""
    @wraps(f)
    def decorated(*args, **kwargs):
        user = get_current_user()
        if not user:
            return jsonify({"error": "Authentication required"}), 401
        return f(user, *args, **kwargs)
    return decorated


def require_admin(f):
    """Decorator to require admin role"""
    @wraps(f)
    def decorated(*args, **kwargs):
        user = get_current_user()
        if not user:
            return jsonify({"error": "Authentication required"}), 401
        if user.role != 'admin':
            return jsonify({"error": "Admin access required"}), 403
        return f(user, *args, **kwargs)
    return decorated


# -----------------------------
# GOOGLE CALENDAR HELPERS
# -----------------------------

def get_google_flow():
    """Create Google OAuth flow"""
    return Flow.from_client_config(
        {
            "web": {
                "client_id": GOOGLE_CLIENT_ID,
                "client_secret": GOOGLE_CLIENT_SECRET,
                "auth_uri": "https://accounts.google.com/o/oauth2/auth",
                "token_uri": "https://oauth2.googleapis.com/token",
                "redirect_uris": [GOOGLE_REDIRECT_URI]
            }
        },
        scopes=[
            'https://www.googleapis.com/auth/calendar',
            'https://www.googleapis.com/auth/calendar.events'
        ],
        redirect_uri=GOOGLE_REDIRECT_URI
    )


def get_calendar_service(user: User):
    """Get Google Calendar API service for user"""
    if not user.google_credentials:
        return None
    
    creds = Credentials.from_authorized_user_info(user.google_credentials)
    return build('calendar', 'v3', credentials=creds)


def create_calendar_event(user: User, meeting: Meeting, attendee_emails: List[str]) -> Optional[str]:
    """Create Google Calendar event for meeting"""
    service = get_calendar_service(user)
    if not service:
        return None
    
    # Build meeting URL
    meeting_url = f"https://{JITSI_DOMAIN}/{meeting.room_name}"
    
    event = {
        'summary': meeting.title,
        'description': f"{meeting.description or ''}\n\nJoin meeting: {meeting_url}",
        'start': {
            'dateTime': meeting.scheduled_start.isoformat(),
            'timeZone': meeting.timezone,
        },
        'end': {
            'dateTime': meeting.scheduled_end.isoformat(),
            'timeZone': meeting.timezone,
        },
        'attendees': [{'email': email} for email in attendee_emails],
        'conferenceData': {
            'createRequest': {
                'requestId': meeting.id,
                'conferenceSolutionKey': {'type': 'addOn'},
            },
            'entryPoints': [{
                'entryPointType': 'video',
                'uri': meeting_url,
                'label': 'Join with Agora'
            }]
        },
        'reminders': {
            'useDefault': False,
            'overrides': [
                {'method': 'email', 'minutes': 24 * 60},
                {'method': 'popup', 'minutes': 15},
            ],
        },
    }
    
    try:
        created_event = service.events().insert(
            calendarId='primary',
            body=event,
            sendUpdates='all'
        ).execute()
        return created_event.get('id')
    except HttpError as e:
        print(f"Calendar API error: {e}")
        return None


def sync_calendar_events(user: User) -> List[Dict]:
    """Sync meetings from Google Calendar"""
    service = get_calendar_service(user)
    if not service:
        return []
    
    # Get events from now to 30 days ahead
    now = datetime.utcnow().isoformat() + 'Z'
    later = (datetime.utcnow() + timedelta(days=30)).isoformat() + 'Z'
    
    try:
        events_result = service.events().list(
            calendarId='primary',
            timeMin=now,
            timeMax=later,
            singleEvents=True,
            orderBy='startTime'
        ).execute()
        return events_result.get('items', [])
    except HttpError as e:
        print(f"Calendar sync error: {e}")
        return []


# -----------------------------
# API ENDPOINTS - AUTH
# -----------------------------

@app.route("/api/health", methods=["GET"])
def health_check():
    """Health check endpoint"""
    return jsonify({
        "status": "healthy",
        "service": "admin-api",
        "version": "1.0.0"
    })


@app.route("/api/auth/register", methods=["POST"])
def register():
    """Register new user and organization"""
    data = request.json or {}
    
    email = data.get("email", "").lower().strip()
    password = data.get("password", "")
    name = data.get("name", "")
    org_name = data.get("organization_name", "")
    
    if not all([email, password, name, org_name]):
        return jsonify({"error": "All fields are required"}), 400
    
    # Check if email exists
    if User.query.filter_by(email=email).first():
        return jsonify({"error": "Email already registered"}), 400
    
    # Create organization
    org_slug = org_name.lower().replace(" ", "-")[:50]
    base_slug = org_slug
    counter = 1
    while Organization.query.filter_by(slug=org_slug).first():
        org_slug = f"{base_slug}-{counter}"
        counter += 1
    
    org = Organization(
        name=org_name,
        slug=org_slug,
        brand_name="Buildly"  # Default branding
    )
    db.session.add(org)
    
    # Create admin user
    user = User(
        email=email,
        name=name,
        password_hash=hash_password(password),
        role="admin",
        organization_id=org.id
    )
    db.session.add(user)
    db.session.commit()
    
    # Log in the user
    session['user_id'] = user.id
    
    return jsonify({
        "user": {
            "id": user.id,
            "email": user.email,
            "name": user.name,
            "role": user.role
        },
        "organization": {
            "id": org.id,
            "name": org.name,
            "slug": org.slug
        }
    }), 201


@app.route("/api/auth/login", methods=["POST"])
def login():
    """Login with email and password"""
    data = request.json or {}
    
    email = data.get("email", "").lower().strip()
    password = data.get("password", "")
    
    user = User.query.filter_by(email=email).first()
    
    if not user or not verify_password(password, user.password_hash):
        return jsonify({"error": "Invalid email or password"}), 401
    
    user.last_login = datetime.utcnow()
    db.session.commit()
    
    session['user_id'] = user.id
    
    return jsonify({
        "user": {
            "id": user.id,
            "email": user.email,
            "name": user.name,
            "role": user.role,
            "avatar_url": user.avatar_url
        },
        "organization": {
            "id": user.organization.id,
            "name": user.organization.name,
            "slug": user.organization.slug,
            "branding": get_branding(user.organization)
        }
    })


@app.route("/api/auth/logout", methods=["POST"])
def logout():
    """Logout current user"""
    session.pop('user_id', None)
    return jsonify({"status": "logged_out"})


@app.route("/api/auth/me", methods=["GET"])
@require_auth
def get_me(user):
    """Get current user info"""
    return jsonify({
        "user": {
            "id": user.id,
            "email": user.email,
            "name": user.name,
            "role": user.role,
            "avatar_url": user.avatar_url,
            "google_connected": user.google_credentials is not None
        },
        "organization": {
            "id": user.organization.id,
            "name": user.organization.name,
            "slug": user.organization.slug,
            "branding": get_branding(user.organization)
        }
    })


# -----------------------------
# API ENDPOINTS - GOOGLE OAUTH
# -----------------------------

@app.route("/api/auth/google/connect", methods=["GET"])
@require_auth
def google_connect(user):
    """Initiate Google OAuth flow"""
    if not GOOGLE_CLIENT_ID:
        return jsonify({"error": "Google OAuth not configured"}), 500
    
    flow = get_google_flow()
    authorization_url, state = flow.authorization_url(
        access_type='offline',
        include_granted_scopes='true',
        prompt='consent'
    )
    
    session['google_oauth_state'] = state
    
    return jsonify({"auth_url": authorization_url})


@app.route("/auth/google/callback", methods=["GET"])
def google_callback():
    """Handle Google OAuth callback"""
    user = get_current_user()
    if not user:
        return redirect("/login?error=not_authenticated")
    
    flow = get_google_flow()
    flow.fetch_token(authorization_response=request.url)
    
    credentials = flow.credentials
    user.google_credentials = {
        'token': credentials.token,
        'refresh_token': credentials.refresh_token,
        'token_uri': credentials.token_uri,
        'client_id': credentials.client_id,
        'client_secret': credentials.client_secret,
        'scopes': credentials.scopes
    }
    db.session.commit()
    
    return redirect("/admin/settings?google=connected")


@app.route("/api/auth/google/disconnect", methods=["POST"])
@require_auth
def google_disconnect(user):
    """Disconnect Google Calendar"""
    user.google_credentials = None
    user.google_calendar_id = None
    db.session.commit()
    
    return jsonify({"status": "disconnected"})


@app.route("/api/calendar/events", methods=["GET"])
@require_auth
def get_calendar_events(user):
    """Get upcoming calendar events"""
    events = sync_calendar_events(user)
    return jsonify({"events": events})


# -----------------------------
# API ENDPOINTS - MEETINGS
# -----------------------------

def generate_room_name() -> str:
    """Generate unique room name"""
    adjectives = ["quick", "bright", "calm", "deep", "fresh", "kind", "swift", "warm"]
    nouns = ["river", "mountain", "forest", "ocean", "meadow", "valley", "sunrise", "breeze"]
    import random
    adj = random.choice(adjectives)
    noun = random.choice(nouns)
    num = random.randint(100, 999)
    return f"{adj}-{noun}-{num}"


@app.route("/api/meetings", methods=["GET"])
@require_auth
def list_meetings(user):
    """List meetings for organization"""
    status_filter = request.args.get("status")
    
    query = Meeting.query.filter_by(organization_id=user.organization_id)
    
    if status_filter:
        query = query.filter_by(status=status_filter)
    
    query = query.order_by(Meeting.scheduled_start.desc())
    meetings = query.limit(100).all()
    
    return jsonify({
        "meetings": [{
            "id": m.id,
            "title": m.title,
            "room_name": m.room_name,
            "scheduled_start": m.scheduled_start.isoformat(),
            "scheduled_end": m.scheduled_end.isoformat(),
            "status": m.status,
            "host": {"id": m.host.id, "name": m.host.name} if m.host else None,
            "participant_count": len(m.participants),
            "transcription_enabled": m.transcription_enabled
        } for m in meetings]
    })


@app.route("/api/meetings", methods=["POST"])
@require_auth
def create_meeting(user):
    """Create a new meeting"""
    data = request.json or {}
    
    title = data.get("title", "New Meeting")
    description = data.get("description", "")
    scheduled_start = data.get("scheduled_start")
    scheduled_end = data.get("scheduled_end")
    timezone = data.get("timezone", "UTC")
    participants = data.get("participants", [])  # List of emails
    
    if not scheduled_start or not scheduled_end:
        return jsonify({"error": "Start and end times are required"}), 400
    
    # Parse dates
    try:
        start_dt = datetime.fromisoformat(scheduled_start.replace('Z', '+00:00'))
        end_dt = datetime.fromisoformat(scheduled_end.replace('Z', '+00:00'))
    except:
        return jsonify({"error": "Invalid date format"}), 400
    
    # Generate unique room name
    room_name = data.get("room_name") or generate_room_name()
    while Meeting.query.filter_by(room_name=room_name).first():
        room_name = generate_room_name()
    
    meeting = Meeting(
        title=title,
        description=description,
        room_name=room_name,
        scheduled_start=start_dt,
        scheduled_end=end_dt,
        timezone=timezone,
        password=data.get("password"),
        waiting_room=data.get("waiting_room", False),
        transcription_enabled=data.get("transcription_enabled", True),
        translation_languages=data.get("translation_languages", []),
        organization_id=user.organization_id,
        host_id=user.id
    )
    db.session.add(meeting)
    
    # Add participants
    participant_emails = []
    for email in participants:
        email = email.strip().lower()
        if email:
            participant = MeetingParticipant(
                meeting_id=meeting.id,
                email=email,
                role="attendee"
            )
            db.session.add(participant)
            participant_emails.append(email)
    
    db.session.commit()
    
    # Create Google Calendar event if connected
    if user.google_credentials and data.get("sync_to_calendar", True):
        google_event_id = create_calendar_event(user, meeting, participant_emails)
        if google_event_id:
            meeting.google_event_id = google_event_id
            db.session.commit()
    
    return jsonify({
        "meeting": {
            "id": meeting.id,
            "title": meeting.title,
            "room_name": meeting.room_name,
            "join_url": f"https://{JITSI_DOMAIN}/{meeting.room_name}",
            "scheduled_start": meeting.scheduled_start.isoformat(),
            "scheduled_end": meeting.scheduled_end.isoformat(),
            "google_event_id": meeting.google_event_id
        }
    }), 201


@app.route("/api/meetings/<meeting_id>", methods=["GET"])
@require_auth
def get_meeting(user, meeting_id):
    """Get meeting details"""
    meeting = Meeting.query.filter_by(
        id=meeting_id,
        organization_id=user.organization_id
    ).first()
    
    if not meeting:
        return jsonify({"error": "Meeting not found"}), 404
    
    return jsonify({
        "meeting": {
            "id": meeting.id,
            "title": meeting.title,
            "description": meeting.description,
            "room_name": meeting.room_name,
            "join_url": f"https://{JITSI_DOMAIN}/{meeting.room_name}",
            "scheduled_start": meeting.scheduled_start.isoformat(),
            "scheduled_end": meeting.scheduled_end.isoformat(),
            "timezone": meeting.timezone,
            "status": meeting.status,
            "password": meeting.password,
            "waiting_room": meeting.waiting_room,
            "transcription_enabled": meeting.transcription_enabled,
            "translation_languages": meeting.translation_languages,
            "host": {
                "id": meeting.host.id,
                "name": meeting.host.name,
                "email": meeting.host.email
            } if meeting.host else None,
            "participants": [{
                "id": p.id,
                "email": p.email,
                "name": p.name,
                "status": p.status,
                "role": p.role
            } for p in meeting.participants],
            "google_event_id": meeting.google_event_id
        }
    })


@app.route("/api/meetings/<meeting_id>", methods=["PUT"])
@require_auth
def update_meeting(user, meeting_id):
    """Update meeting details"""
    meeting = Meeting.query.filter_by(
        id=meeting_id,
        organization_id=user.organization_id
    ).first()
    
    if not meeting:
        return jsonify({"error": "Meeting not found"}), 404
    
    data = request.json or {}
    
    if "title" in data:
        meeting.title = data["title"]
    if "description" in data:
        meeting.description = data["description"]
    if "scheduled_start" in data:
        meeting.scheduled_start = datetime.fromisoformat(data["scheduled_start"].replace('Z', '+00:00'))
    if "scheduled_end" in data:
        meeting.scheduled_end = datetime.fromisoformat(data["scheduled_end"].replace('Z', '+00:00'))
    if "password" in data:
        meeting.password = data["password"]
    if "waiting_room" in data:
        meeting.waiting_room = data["waiting_room"]
    if "transcription_enabled" in data:
        meeting.transcription_enabled = data["transcription_enabled"]
    if "translation_languages" in data:
        meeting.translation_languages = data["translation_languages"]
    
    db.session.commit()
    
    return jsonify({"status": "updated", "meeting_id": meeting.id})


@app.route("/api/meetings/<meeting_id>", methods=["DELETE"])
@require_auth
def delete_meeting(user, meeting_id):
    """Cancel/delete a meeting"""
    meeting = Meeting.query.filter_by(
        id=meeting_id,
        organization_id=user.organization_id
    ).first()
    
    if not meeting:
        return jsonify({"error": "Meeting not found"}), 404
    
    meeting.status = "cancelled"
    db.session.commit()
    
    # TODO: Delete Google Calendar event if exists
    # TODO: Send cancellation emails
    
    return jsonify({"status": "cancelled", "meeting_id": meeting.id})


@app.route("/api/meetings/<meeting_id>/join", methods=["GET"])
def get_join_info(meeting_id):
    """Get meeting join information (public endpoint)"""
    meeting = Meeting.query.get(meeting_id)
    
    if not meeting:
        return jsonify({"error": "Meeting not found"}), 404
    
    org = meeting.organization
    
    return jsonify({
        "meeting": {
            "id": meeting.id,
            "title": meeting.title,
            "room_name": meeting.room_name,
            "status": meeting.status,
            "password_required": meeting.password is not None,
            "waiting_room": meeting.waiting_room,
            "transcription_enabled": meeting.transcription_enabled,
            "translation_languages": meeting.translation_languages
        },
        "branding": get_branding(org),
        "jitsi": {
            "domain": JITSI_DOMAIN
        }
    })


# -----------------------------
# API ENDPOINTS - BRANDING
# -----------------------------

def get_branding(org: Organization) -> Dict:
    """Get branding settings for organization"""
    return {
        "brand_name": org.brand_name or "Buildly",
        "logo_url": org.logo_url or "/static/buildly-logo.svg",
        "favicon_url": org.favicon_url or "/static/favicon.ico",
        "primary_color": org.primary_color or "#6366f1",
        "secondary_color": org.secondary_color or "#8b5cf6",
        "accent_color": org.accent_color or "#06b6d4"
    }


@app.route("/api/branding", methods=["GET"])
@require_auth
def get_org_branding(user):
    """Get organization branding settings"""
    return jsonify({"branding": get_branding(user.organization)})


@app.route("/api/branding", methods=["PUT"])
@require_admin
def update_branding(user):
    """Update organization branding"""
    data = request.json or {}
    org = user.organization
    
    if "brand_name" in data:
        org.brand_name = data["brand_name"]
    if "logo_url" in data:
        org.logo_url = data["logo_url"]
    if "favicon_url" in data:
        org.favicon_url = data["favicon_url"]
    if "primary_color" in data:
        org.primary_color = data["primary_color"]
    if "secondary_color" in data:
        org.secondary_color = data["secondary_color"]
    if "accent_color" in data:
        org.accent_color = data["accent_color"]
    
    db.session.commit()
    
    return jsonify({"branding": get_branding(org)})


@app.route("/api/branding/preview", methods=["POST"])
@require_admin
def preview_branding(user):
    """Preview branding without saving"""
    data = request.json or {}
    org = user.organization
    
    preview = {
        "brand_name": data.get("brand_name", org.brand_name),
        "logo_url": data.get("logo_url", org.logo_url),
        "favicon_url": data.get("favicon_url", org.favicon_url),
        "primary_color": data.get("primary_color", org.primary_color),
        "secondary_color": data.get("secondary_color", org.secondary_color),
        "accent_color": data.get("accent_color", org.accent_color)
    }
    
    return jsonify({"branding": preview})


# -----------------------------
# API ENDPOINTS - ORGANIZATION
# -----------------------------

@app.route("/api/organization/users", methods=["GET"])
@require_admin
def list_org_users(user):
    """List users in organization"""
    users = User.query.filter_by(organization_id=user.organization_id).all()
    
    return jsonify({
        "users": [{
            "id": u.id,
            "email": u.email,
            "name": u.name,
            "role": u.role,
            "avatar_url": u.avatar_url,
            "last_login": u.last_login.isoformat() if u.last_login else None,
            "google_connected": u.google_credentials is not None
        } for u in users]
    })


@app.route("/api/organization/users", methods=["POST"])
@require_admin
def invite_user(user):
    """Invite new user to organization"""
    data = request.json or {}
    
    email = data.get("email", "").lower().strip()
    name = data.get("name", "")
    role = data.get("role", "member")
    
    if not email or not name:
        return jsonify({"error": "Email and name are required"}), 400
    
    if User.query.filter_by(email=email).first():
        return jsonify({"error": "Email already registered"}), 400
    
    # Create user with temporary password
    temp_password = secrets.token_urlsafe(12)
    
    new_user = User(
        email=email,
        name=name,
        password_hash=hash_password(temp_password),
        role=role,
        organization_id=user.organization_id
    )
    db.session.add(new_user)
    db.session.commit()
    
    # TODO: Send invitation email with temporary password
    
    return jsonify({
        "user": {
            "id": new_user.id,
            "email": new_user.email,
            "name": new_user.name,
            "role": new_user.role
        },
        "temporary_password": temp_password  # Remove in production, send via email
    }), 201


# -----------------------------
# PUBLIC BRANDING ENDPOINT
# -----------------------------

@app.route("/api/public/branding/<org_slug>", methods=["GET"])
def get_public_branding(org_slug):
    """Get branding for organization by slug (public)"""
    org = Organization.query.filter_by(slug=org_slug).first()
    
    if not org:
        # Return default Buildly branding
        return jsonify({
            "branding": {
                "brand_name": "Buildly",
                "logo_url": "/static/buildly-logo.svg",
                "favicon_url": "/static/favicon.ico",
                "primary_color": "#6366f1",
                "secondary_color": "#8b5cf6",
                "accent_color": "#06b6d4"
            }
        })
    
    return jsonify({"branding": get_branding(org)})


# -----------------------------
# STARTUP
# -----------------------------

with app.app_context():
    db.create_all()
    
    # Create default organization if none exists
    if not Organization.query.first():
        default_org = Organization(
            name="Buildly",
            slug="buildly",
            brand_name="Buildly"
        )
        db.session.add(default_org)
        
        # Create demo admin user
        demo_user = User(
            email="admin@buildly.io",
            name="Admin",
            password_hash=hash_password("admin123"),
            role="admin",
            organization_id=default_org.id
        )
        db.session.add(demo_user)
        db.session.commit()
        print("Created default organization and admin user")


if __name__ == "__main__":
    app.run(
        host="0.0.0.0",
        port=5000,
        debug=os.environ.get("DEBUG", "false").lower() == "true"
    )
