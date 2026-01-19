"""
AI Gateway Service for Agora Video Conferencing Platform

This service handles:
- Meeting event aggregation from transcription service
- Structured event streaming to AI note-takers
- WebSocket connections for real-time clients
- Meeting summary and notes generation hooks
- Webhook forwarding to external systems

The AI Gateway acts as the central hub for all meeting intelligence,
collecting transcription events and making them available to consumers.
"""

import os
import json
import logging
from datetime import datetime
from typing import Dict, List, Optional, Any
from collections import defaultdict

from flask import Flask, request, jsonify, Response
from flask_socketio import SocketIO, emit, join_room, leave_room

# -----------------------------
# CONFIGURATION
# -----------------------------

logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)

# -----------------------------
# FLASK + SOCKETIO SETUP
# -----------------------------

app = Flask(__name__)
app.config['SECRET_KEY'] = os.environ.get("SECRET_KEY", "agora-gateway-secret")

socketio = SocketIO(
    app,
    cors_allowed_origins="*",
    async_mode='threading',
    ping_timeout=60,
    ping_interval=25
)

# -----------------------------
# MEETING EVENT STORAGE
# -----------------------------

class MeetingEventStore:
    """
    In-memory storage for meeting events.
    
    In production, this would be backed by Redis or a database
    for persistence and horizontal scaling.
    """
    
    def __init__(self, max_events_per_meeting: int = 10000):
        self.max_events = max_events_per_meeting
        
        # Events indexed by meeting ID
        self.events: Dict[str, List[Dict]] = defaultdict(list)
        
        # Meeting metadata
        self.meetings: Dict[str, Dict] = {}
        
        # Webhook subscriptions
        self.webhooks: Dict[str, List[str]] = defaultdict(list)
    
    def add_event(self, event: Dict) -> bool:
        """
        Add an event to the store.
        
        Args:
            event: Meeting event dict with 'meeting_id' and 'event_type'
        
        Returns:
            True if event was stored successfully
        """
        meeting_id = event.get("meeting_id")
        if not meeting_id:
            return False
        
        # Enforce max events per meeting
        if len(self.events[meeting_id]) >= self.max_events:
            # Remove oldest events (keep last 80%)
            cutoff = int(self.max_events * 0.2)
            self.events[meeting_id] = self.events[meeting_id][cutoff:]
        
        # Add timestamp if not present
        if "received_at" not in event:
            event["received_at"] = datetime.utcnow().isoformat() + "Z"
        
        self.events[meeting_id].append(event)
        
        # Update meeting metadata
        if meeting_id not in self.meetings:
            self.meetings[meeting_id] = {
                "meeting_id": meeting_id,
                "started_at": event.get("timestamp"),
                "event_count": 0,
                "participants": set(),
                "languages_detected": set()
            }
        
        self.meetings[meeting_id]["event_count"] = len(self.events[meeting_id])
        self.meetings[meeting_id]["last_activity"] = event.get("timestamp")
        
        # Track participants
        if "participant_id" in event:
            self.meetings[meeting_id]["participants"].add(event["participant_id"])
        
        # Track languages
        payload = event.get("payload", {})
        if "language" in payload:
            self.meetings[meeting_id]["languages_detected"].add(payload["language"])
        
        return True
    
    def get_events(
        self,
        meeting_id: str,
        event_types: List[str] = None,
        since: str = None,
        limit: int = None
    ) -> List[Dict]:
        """
        Retrieve events for a meeting with optional filtering.
        
        Args:
            meeting_id: Meeting identifier
            event_types: Filter by event types (e.g., ['transcription.segment'])
            since: ISO timestamp to filter events after
            limit: Maximum number of events to return
        
        Returns:
            List of matching events
        """
        events = self.events.get(meeting_id, [])
        
        # Filter by event type
        if event_types:
            events = [e for e in events if e.get("event_type") in event_types]
        
        # Filter by timestamp
        if since:
            events = [e for e in events if e.get("timestamp", "") > since]
        
        # Apply limit
        if limit:
            events = events[-limit:]
        
        return events
    
    def get_transcript(self, meeting_id: str) -> List[Dict]:
        """Get only transcription segments for a meeting."""
        return self.get_events(
            meeting_id,
            event_types=["transcription.segment"]
        )
    
    def get_meeting_summary(self, meeting_id: str) -> Optional[Dict]:
        """Get meeting metadata and statistics."""
        if meeting_id not in self.meetings:
            return None
        
        meta = self.meetings[meeting_id].copy()
        
        # Convert sets to lists for JSON serialization
        meta["participants"] = list(meta.get("participants", set()))
        meta["languages_detected"] = list(meta.get("languages_detected", set()))
        
        # Add transcript preview
        transcript = self.get_transcript(meeting_id)
        if transcript:
            meta["transcript_preview"] = " ".join(
                t.get("payload", {}).get("text", "")[:100]
                for t in transcript[-5:]
            )
        
        return meta
    
    def end_meeting(self, meeting_id: str) -> Optional[Dict]:
        """
        Mark meeting as ended and return final summary.
        Events are retained for later retrieval.
        """
        if meeting_id not in self.meetings:
            return None
        
        self.meetings[meeting_id]["ended_at"] = datetime.utcnow().isoformat() + "Z"
        return self.get_meeting_summary(meeting_id)
    
    def add_webhook(self, meeting_id: str, url: str):
        """Register a webhook URL for meeting events."""
        if url not in self.webhooks[meeting_id]:
            self.webhooks[meeting_id].append(url)
    
    def get_webhooks(self, meeting_id: str) -> List[str]:
        """Get registered webhooks for a meeting."""
        return self.webhooks.get(meeting_id, [])

# Global event store
event_store = MeetingEventStore()

# -----------------------------
# WEBHOOK FORWARDING
# -----------------------------

def forward_to_webhooks(event: Dict):
    """
    Forward event to registered webhook URLs.
    
    This runs asynchronously to not block event ingestion.
    """
    import requests
    
    meeting_id = event.get("meeting_id")
    webhooks = event_store.get_webhooks(meeting_id)
    
    for url in webhooks:
        try:
            requests.post(
                url,
                json=event,
                headers={"Content-Type": "application/json"},
                timeout=5
            )
            logger.debug(f"Forwarded event to webhook: {url}")
        except Exception as e:
            logger.warning(f"Webhook forward failed ({url}): {e}")

# -----------------------------
# REST API ENDPOINTS
# -----------------------------

@app.route("/health", methods=["GET"])
def health_check():
    """Health check endpoint."""
    return jsonify({
        "status": "healthy",
        "service": "ai-gateway",
        "active_meetings": len(event_store.meetings)
    })

@app.route("/event", methods=["POST"])
def ingest_event():
    """
    Ingest a meeting event from the transcription service.
    
    This is the main entry point for all meeting events.
    Events are stored and broadcast to connected WebSocket clients.
    
    Expected JSON:
        - event_type: Type of event (e.g., 'transcription.segment')
        - meeting_id: Unique meeting identifier
        - timestamp: ISO timestamp
        - payload: Event-specific data
        - participant_id: Optional participant identifier
    """
    event = request.json
    
    if not event:
        return jsonify({"error": "No event data provided"}), 400
    
    meeting_id = event.get("meeting_id")
    event_type = event.get("event_type")
    
    if not meeting_id or not event_type:
        return jsonify({"error": "meeting_id and event_type required"}), 400
    
    # Store the event
    event_store.add_event(event)
    
    # Broadcast to WebSocket subscribers
    socketio.emit("meeting_event", event, room=meeting_id)
    
    # Also broadcast to global room for system-wide listeners
    socketio.emit("global_event", event, room="global")
    
    # Forward to webhooks asynchronously
    import threading
    webhook_thread = threading.Thread(
        target=forward_to_webhooks,
        args=(event,),
        daemon=True
    )
    webhook_thread.start()
    
    logger.debug(f"Event ingested: {event_type} for meeting {meeting_id}")
    
    return jsonify({
        "status": "ok",
        "event_type": event_type,
        "meeting_id": meeting_id
    })

@app.route("/events/<meeting_id>", methods=["GET"])
def get_events(meeting_id: str):
    """
    Retrieve events for a specific meeting.
    
    Query parameters:
        - type: Filter by event type (comma-separated)
        - since: ISO timestamp to filter events after
        - limit: Maximum number of events
    """
    event_types = request.args.get("type")
    if event_types:
        event_types = event_types.split(",")
    
    since = request.args.get("since")
    limit = request.args.get("limit", type=int)
    
    events = event_store.get_events(
        meeting_id,
        event_types=event_types,
        since=since,
        limit=limit
    )
    
    return jsonify({
        "meeting_id": meeting_id,
        "events": events,
        "count": len(events)
    })

@app.route("/transcript/<meeting_id>", methods=["GET"])
def get_transcript(meeting_id: str):
    """
    Get the full transcript for a meeting.
    
    Returns transcription segments with speaker information.
    """
    transcript_events = event_store.get_transcript(meeting_id)
    
    # Format for easy consumption
    transcript = []
    for event in transcript_events:
        payload = event.get("payload", {})
        transcript.append({
            "timestamp": event.get("timestamp"),
            "speaker_id": payload.get("speaker_id"),
            "speaker_name": payload.get("speaker_name"),
            "text": payload.get("text"),
            "language": payload.get("language")
        })
    
    return jsonify({
        "meeting_id": meeting_id,
        "transcript": transcript,
        "segment_count": len(transcript)
    })

@app.route("/transcript/<meeting_id>/text", methods=["GET"])
def get_transcript_text(meeting_id: str):
    """
    Get plain text transcript for a meeting.
    
    Useful for feeding into summarization or note-taking AI.
    """
    transcript_events = event_store.get_transcript(meeting_id)
    
    lines = []
    for event in transcript_events:
        payload = event.get("payload", {})
        speaker = payload.get("speaker_name", "Unknown")
        text = payload.get("text", "")
        if text:
            lines.append(f"[{speaker}]: {text}")
    
    return Response(
        "\n".join(lines),
        mimetype="text/plain"
    )

@app.route("/meeting/<meeting_id>", methods=["GET"])
def get_meeting(meeting_id: str):
    """Get meeting metadata and summary."""
    summary = event_store.get_meeting_summary(meeting_id)
    
    if summary:
        return jsonify(summary)
    else:
        return jsonify({"error": "Meeting not found"}), 404

@app.route("/meeting/<meeting_id>/end", methods=["POST"])
def end_meeting(meeting_id: str):
    """Mark a meeting as ended."""
    summary = event_store.end_meeting(meeting_id)
    
    if summary:
        # Emit meeting ended event
        event = {
            "event_type": "meeting.ended",
            "meeting_id": meeting_id,
            "timestamp": datetime.utcnow().isoformat() + "Z",
            "payload": summary
        }
        socketio.emit("meeting_event", event, room=meeting_id)
        
        return jsonify(summary)
    else:
        return jsonify({"error": "Meeting not found"}), 404

@app.route("/meetings", methods=["GET"])
def list_meetings():
    """List all meetings with basic stats."""
    meetings = []
    for meeting_id, meta in event_store.meetings.items():
        meetings.append({
            "meeting_id": meeting_id,
            "started_at": meta.get("started_at"),
            "event_count": meta.get("event_count", 0),
            "participant_count": len(meta.get("participants", set())),
            "ended": "ended_at" in meta
        })
    
    return jsonify({
        "meetings": meetings,
        "count": len(meetings)
    })

@app.route("/webhook/<meeting_id>", methods=["POST"])
def register_webhook(meeting_id: str):
    """
    Register a webhook URL for meeting events.
    
    Events will be POSTed to this URL in real-time.
    
    Expected JSON:
        - url: Webhook URL to receive events
    """
    data = request.json or {}
    url = data.get("url")
    
    if not url:
        return jsonify({"error": "url required"}), 400
    
    event_store.add_webhook(meeting_id, url)
    
    return jsonify({
        "status": "registered",
        "meeting_id": meeting_id,
        "webhook_url": url
    })

# -----------------------------
# SERVER-SENT EVENTS ENDPOINT
# -----------------------------

@app.route("/stream/<meeting_id>", methods=["GET"])
def stream_events(meeting_id: str):
    """
    Server-Sent Events (SSE) endpoint for meeting events.
    
    This provides an alternative to WebSockets for clients
    that prefer HTTP-based streaming.
    """
    def generate():
        import queue
        import time
        
        # Create a queue for this client
        client_queue = queue.Queue()
        
        # Track last event index
        last_index = len(event_store.events.get(meeting_id, []))
        
        # Send initial connection event
        yield f"event: connected\ndata: {json.dumps({'meeting_id': meeting_id})}\n\n"
        
        while True:
            # Check for new events
            current_events = event_store.events.get(meeting_id, [])
            
            if len(current_events) > last_index:
                # Send new events
                for event in current_events[last_index:]:
                    yield f"event: {event.get('event_type', 'unknown')}\ndata: {json.dumps(event)}\n\n"
                last_index = len(current_events)
            
            # Heartbeat every 30 seconds
            yield f": heartbeat\n\n"
            time.sleep(1)
    
    return Response(
        generate(),
        mimetype="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no"
        }
    )

# -----------------------------
# WEBSOCKET HANDLERS
# -----------------------------

@socketio.on("connect")
def handle_connect():
    """Handle new WebSocket connection."""
    logger.info(f"Client connected: {request.sid}")
    emit("status", {
        "connected": True,
        "service": "ai-gateway"
    })

@socketio.on("disconnect")
def handle_disconnect():
    """Handle WebSocket disconnection."""
    logger.info(f"Client disconnected: {request.sid}")

@socketio.on("subscribe")
def handle_subscribe(data):
    """
    Subscribe to events for a specific meeting.
    
    Expects:
        - meeting_id: Meeting to subscribe to
        - replay: Boolean, whether to replay past events
    """
    meeting_id = data.get("meeting_id")
    replay = data.get("replay", False)
    
    if not meeting_id:
        emit("error", {"message": "meeting_id required"})
        return
    
    # Join the room for this meeting
    join_room(meeting_id)
    
    logger.info(f"Client {request.sid} subscribed to meeting {meeting_id}")
    
    emit("subscribed", {
        "meeting_id": meeting_id
    })
    
    # Replay past events if requested
    if replay:
        past_events = event_store.get_events(meeting_id)
        for event in past_events:
            emit("meeting_event", event)

@socketio.on("subscribe_global")
def handle_subscribe_global():
    """Subscribe to all meeting events (for admin/monitoring)."""
    join_room("global")
    emit("subscribed", {"scope": "global"})
    logger.info(f"Client {request.sid} subscribed to global events")

@socketio.on("unsubscribe")
def handle_unsubscribe(data):
    """Unsubscribe from meeting events."""
    meeting_id = data.get("meeting_id")
    
    if meeting_id:
        leave_room(meeting_id)
        emit("unsubscribed", {"meeting_id": meeting_id})
    elif data.get("scope") == "global":
        leave_room("global")
        emit("unsubscribed", {"scope": "global"})

# -----------------------------
# AI NOTE-TAKER HELPER ENDPOINTS
# -----------------------------

@app.route("/notes/<meeting_id>/context", methods=["GET"])
def get_notes_context(meeting_id: str):
    """
    Get meeting context formatted for AI note-taking.
    
    Returns structured data suitable for feeding into an LLM
    for meeting summary generation.
    """
    summary = event_store.get_meeting_summary(meeting_id)
    
    if not summary:
        return jsonify({"error": "Meeting not found"}), 404
    
    transcript_events = event_store.get_transcript(meeting_id)
    
    # Build structured context
    context = {
        "meeting_id": meeting_id,
        "metadata": {
            "started_at": summary.get("started_at"),
            "ended_at": summary.get("ended_at"),
            "participants": summary.get("participants", []),
            "languages": summary.get("languages_detected", [])
        },
        "transcript": [],
        "statistics": {
            "total_segments": len(transcript_events),
            "unique_speakers": len(set(
                e.get("payload", {}).get("speaker_id")
                for e in transcript_events
            ))
        }
    }
    
    # Format transcript for AI consumption
    for event in transcript_events:
        payload = event.get("payload", {})
        context["transcript"].append({
            "time": event.get("timestamp"),
            "speaker": payload.get("speaker_name"),
            "text": payload.get("text"),
            "language": payload.get("language")
        })
    
    return jsonify(context)

@app.route("/notes/<meeting_id>/prompt", methods=["GET"])
def get_notes_prompt(meeting_id: str):
    """
    Get a ready-to-use prompt for meeting summarization.
    
    This can be sent directly to an LLM API for notes generation.
    """
    transcript_events = event_store.get_transcript(meeting_id)
    
    if not transcript_events:
        return jsonify({"error": "No transcript available"}), 404
    
    # Build transcript text
    lines = []
    for event in transcript_events:
        payload = event.get("payload", {})
        speaker = payload.get("speaker_name", "Unknown")
        text = payload.get("text", "")
        if text:
            lines.append(f"{speaker}: {text}")
    
    transcript_text = "\n".join(lines)
    
    # Create prompt
    prompt = f"""Please analyze the following meeting transcript and provide:

1. **Meeting Summary**: A 2-3 paragraph overview of the discussion
2. **Key Points**: Bullet points of the main topics discussed
3. **Action Items**: Any tasks or follow-ups mentioned
4. **Decisions Made**: Any conclusions or agreements reached
5. **Questions Raised**: Open questions that need follow-up

---
TRANSCRIPT:
---
{transcript_text}
---

Please format your response in Markdown."""
    
    return Response(prompt, mimetype="text/plain")

# -----------------------------
# STARTUP
# -----------------------------

if __name__ == "__main__":
    logger.info("Starting AI Gateway on port 9100")
    socketio.run(
        app,
        host="0.0.0.0",
        port=9100,
        debug=os.environ.get("DEBUG", "false").lower() == "true",
        allow_unsafe_werkzeug=True
    )
