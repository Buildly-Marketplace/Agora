"""
Agora Client Example - Connecting to the Meeting Events Stream

This example demonstrates how to:
1. Connect to the AI Gateway via WebSocket
2. Subscribe to meeting events (transcription, translation)
3. Process events for note-taking or other AI applications

Usage:
    python client_example.py <meeting_id>

Requirements:
    pip install python-socketio requests
"""

import sys
import json
import requests
import socketio

# Configuration
AI_GATEWAY_URL = "http://localhost:9100"

# Create Socket.IO client
sio = socketio.Client()


# -----------------------------
# WEBSOCKET EVENT HANDLERS
# -----------------------------

@sio.event
def connect():
    """Called when connected to the server."""
    print("✓ Connected to AI Gateway")

@sio.event
def disconnect():
    """Called when disconnected from the server."""
    print("✗ Disconnected from AI Gateway")

@sio.event
def status(data):
    """Server status message."""
    print(f"  Server status: {data}")

@sio.event
def subscribed(data):
    """Confirmation of subscription."""
    print(f"✓ Subscribed to: {data}")

@sio.event
def meeting_event(data):
    """
    Handle incoming meeting events.
    
    Event types:
    - participant.joined: A participant joined the meeting
    - participant.left: A participant left the meeting
    - transcription.segment: A new transcription segment
    - translation.available: Translation of a segment
    - meeting.ended: The meeting has ended
    """
    event_type = data.get("event_type", "unknown")
    payload = data.get("payload", {})
    timestamp = data.get("timestamp", "")
    
    # Handle different event types
    if event_type == "transcription.segment":
        speaker = payload.get("speaker_name", "Unknown")
        text = payload.get("text", "")
        language = payload.get("language", "")
        print(f"\n📝 [{speaker}] ({language}): {text}")
        
    elif event_type == "translation.available":
        original = payload.get("original_text", "")
        translated = payload.get("translated_text", "")
        from_lang = payload.get("from_language", "")
        to_lang = payload.get("to_language", "")
        print(f"   🌐 {from_lang}→{to_lang}: {translated}")
        
    elif event_type == "participant.joined":
        participant = payload.get("participant", {})
        name = participant.get("name", "Unknown")
        lang = participant.get("language", "en")
        print(f"\n👋 {name} joined (language: {lang})")
        
    elif event_type == "participant.left":
        participant = payload.get("participant", {})
        name = participant.get("name", "Unknown")
        print(f"\n👋 {name} left the meeting")
        
    elif event_type == "meeting.ended":
        print(f"\n🏁 Meeting ended")
        print(f"   Summary: {json.dumps(payload, indent=2)}")
        
    else:
        print(f"\n📌 Event: {event_type}")
        print(f"   Payload: {json.dumps(payload, indent=2)}")

@sio.event
def error(data):
    """Handle error messages."""
    print(f"\n❌ Error: {data.get('message', 'Unknown error')}")


# -----------------------------
# MAIN CLIENT LOGIC
# -----------------------------

def subscribe_to_meeting(meeting_id: str, replay: bool = True):
    """
    Subscribe to a meeting's event stream.
    
    Args:
        meeting_id: The meeting to subscribe to
        replay: Whether to replay past events
    """
    sio.emit("subscribe", {
        "meeting_id": meeting_id,
        "replay": replay
    })

def get_transcript(meeting_id: str):
    """Fetch the current transcript via REST API."""
    response = requests.get(f"{AI_GATEWAY_URL}/transcript/{meeting_id}")
    if response.status_code == 200:
        return response.json()
    return None

def get_meeting_context(meeting_id: str):
    """Fetch meeting context for AI note-taking."""
    response = requests.get(f"{AI_GATEWAY_URL}/notes/{meeting_id}/context")
    if response.status_code == 200:
        return response.json()
    return None

def main():
    if len(sys.argv) < 2:
        print("Usage: python client_example.py <meeting_id>")
        print("\nExample:")
        print("  python client_example.py my-meeting-room")
        sys.exit(1)
    
    meeting_id = sys.argv[1]
    
    print(f"""
╔══════════════════════════════════════════════════════════════╗
║  AGORA Meeting Events Client                                  ║
║  Connecting to: {meeting_id:<43}  ║
╚══════════════════════════════════════════════════════════════╝
""")
    
    try:
        # Connect to AI Gateway
        print(f"Connecting to {AI_GATEWAY_URL}...")
        sio.connect(AI_GATEWAY_URL)
        
        # Subscribe to meeting events
        subscribe_to_meeting(meeting_id, replay=True)
        
        # Keep running until interrupted
        print("\nListening for events (Ctrl+C to exit)...")
        sio.wait()
        
    except KeyboardInterrupt:
        print("\n\nDisconnecting...")
        sio.disconnect()
        
        # Optionally fetch final transcript
        print("\nFetching final transcript...")
        transcript = get_transcript(meeting_id)
        if transcript and transcript.get("segment_count", 0) > 0:
            print(f"\nTotal segments: {transcript['segment_count']}")
            print("\nFull transcript:")
            print("-" * 60)
            for segment in transcript.get("transcript", []):
                speaker = segment.get("speaker_name", "Unknown")
                text = segment.get("text", "")
                print(f"[{speaker}]: {text}")
        
    except Exception as e:
        print(f"Error: {e}")
        sys.exit(1)


if __name__ == "__main__":
    main()
