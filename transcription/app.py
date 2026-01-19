"""
Transcription Service for Agora Video Conferencing Platform

This service handles:
- Real-time audio transcription using faster-whisper
- Language detection
- Translation using Argos Translate
- WebSocket streaming for live transcription updates
- Jigasi audio bridge integration

Dependencies: faster-whisper, flask, flask-socketio, argostranslate
"""

import os
import io
import json
import time
import queue
import threading
import tempfile
import logging
from datetime import datetime
from typing import Optional, Dict, Any, Generator

from flask import Flask, request, jsonify
from flask_socketio import SocketIO, emit, join_room, leave_room
from faster_whisper import WhisperModel

# Argos Translate for offline translation
import argostranslate.package
import argostranslate.translate

# -----------------------------
# CONFIGURATION
# -----------------------------

logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)

# Environment configuration
WHISPER_MODEL = os.environ.get("WHISPER_MODEL", "small")
MODEL_DEVICE = os.environ.get("MODEL_DEVICE", "cpu")
COMPUTE_TYPE = os.environ.get("COMPUTE_TYPE", "int8")
AI_GATEWAY_URL = os.environ.get("AI_GATEWAY_URL", "http://ai-gateway:9100")

# -----------------------------
# FLASK + SOCKETIO SETUP
# -----------------------------

app = Flask(__name__)
app.config['SECRET_KEY'] = os.environ.get("SECRET_KEY", "agora-transcription-secret")

socketio = SocketIO(
    app,
    cors_allowed_origins="*",
    async_mode='threading',
    ping_timeout=60,
    ping_interval=25
)

# -----------------------------
# MODEL INITIALIZATION
# -----------------------------

logger.info(f"Loading Whisper model: {WHISPER_MODEL} on {MODEL_DEVICE}")
whisper_model = WhisperModel(
    WHISPER_MODEL,
    device=MODEL_DEVICE,
    compute_type=COMPUTE_TYPE
)
logger.info("Whisper model loaded successfully")

# -----------------------------
# TRANSLATION SETUP (ARGOS)
# -----------------------------

# Cache for installed language pairs
installed_languages: Dict[str, Any] = {}

def initialize_translation_packages():
    """
    Download and install common language packages for Argos Translate.
    This runs at startup to ensure offline capability.
    """
    logger.info("Initializing Argos Translate packages...")
    
    # Update package index
    argostranslate.package.update_package_index()
    available_packages = argostranslate.package.get_available_packages()
    
    # Common language pairs to pre-install
    # Format: (from_code, to_code)
    common_pairs = [
        ("en", "es"), ("es", "en"),
        ("en", "fr"), ("fr", "en"),
        ("en", "de"), ("de", "en"),
        ("en", "pt"), ("pt", "en"),
        ("en", "zh"), ("zh", "en"),
        ("en", "ja"), ("ja", "en"),
        ("en", "ko"), ("ko", "en"),
        ("en", "ar"), ("ar", "en"),
        ("en", "ru"), ("ru", "en"),
    ]
    
    for from_code, to_code in common_pairs:
        try:
            # Find matching package
            package = next(
                (p for p in available_packages 
                 if p.from_code == from_code and p.to_code == to_code),
                None
            )
            if package:
                # Check if already installed
                installed = argostranslate.package.get_installed_packages()
                if not any(p.from_code == from_code and p.to_code == to_code for p in installed):
                    logger.info(f"Installing translation package: {from_code} -> {to_code}")
                    argostranslate.package.install_from_path(package.download())
        except Exception as e:
            logger.warning(f"Failed to install {from_code}->{to_code}: {e}")
    
    # Cache installed languages
    refresh_installed_languages()
    logger.info(f"Translation packages ready. Installed pairs: {len(installed_languages)}")

def refresh_installed_languages():
    """Refresh the cache of installed language pairs."""
    global installed_languages
    installed_languages = {}
    
    for pkg in argostranslate.package.get_installed_packages():
        key = f"{pkg.from_code}->{pkg.to_code}"
        installed_languages[key] = pkg

def translate_text(text: str, from_lang: str, to_lang: str) -> Optional[str]:
    """
    Translate text using Argos Translate.
    
    Args:
        text: Source text to translate
        from_lang: Source language code (e.g., 'en')
        to_lang: Target language code (e.g., 'es')
    
    Returns:
        Translated text or None if translation unavailable
    """
    if from_lang == to_lang:
        return text
    
    try:
        translated = argostranslate.translate.translate(text, from_lang, to_lang)
        return translated
    except Exception as e:
        logger.error(f"Translation failed ({from_lang}->{to_lang}): {e}")
        return None

# -----------------------------
# MEETING SESSION MANAGEMENT
# -----------------------------

class MeetingSession:
    """
    Represents an active meeting session with transcription state.
    Tracks participants, manages audio streams, and emits events.
    """
    
    def __init__(self, meeting_id: str, config: Dict = None):
        self.meeting_id = meeting_id
        self.created_at = datetime.utcnow().isoformat()
        self.config = config or {}
        
        # Participant tracking
        self.participants: Dict[str, Dict] = {}
        
        # Transcription state
        self.transcript_segments: list = []
        self.segment_counter = 0
        
        # Target languages for translation
        self.target_languages: set = set(self.config.get("target_languages", ["en"]))
        
        # Audio buffer for streaming (per participant)
        self.audio_buffers: Dict[str, io.BytesIO] = {}
        
        logger.info(f"Meeting session created: {meeting_id}")
    
    def add_participant(self, participant_id: str, name: str, language: str = "en"):
        """Register a participant in the meeting."""
        self.participants[participant_id] = {
            "id": participant_id,
            "name": name,
            "language": language,
            "joined_at": datetime.utcnow().isoformat()
        }
        self.target_languages.add(language)
        logger.info(f"Participant joined {self.meeting_id}: {name} ({language})")
        return self.participants[participant_id]
    
    def remove_participant(self, participant_id: str):
        """Remove a participant from the meeting."""
        if participant_id in self.participants:
            name = self.participants[participant_id]["name"]
            del self.participants[participant_id]
            logger.info(f"Participant left {self.meeting_id}: {name}")
    
    def get_next_segment_id(self) -> int:
        """Generate unique segment ID for transcription."""
        self.segment_counter += 1
        return self.segment_counter

# Active meeting sessions
active_sessions: Dict[str, MeetingSession] = {}

def get_or_create_session(meeting_id: str, config: Dict = None) -> MeetingSession:
    """Get existing session or create new one."""
    if meeting_id not in active_sessions:
        active_sessions[meeting_id] = MeetingSession(meeting_id, config)
    return active_sessions[meeting_id]

def end_session(meeting_id: str) -> Optional[Dict]:
    """End a meeting session and return final transcript."""
    if meeting_id in active_sessions:
        session = active_sessions[meeting_id]
        summary = {
            "meeting_id": meeting_id,
            "duration_segments": session.segment_counter,
            "participants": list(session.participants.values()),
            "transcript_count": len(session.transcript_segments)
        }
        del active_sessions[meeting_id]
        logger.info(f"Meeting session ended: {meeting_id}")
        return summary
    return None

# -----------------------------
# TRANSCRIPTION FUNCTIONS
# -----------------------------

def convert_audio_to_wav(audio_data: bytes, input_format: str = 'webm') -> bytes:
    """
    Convert audio from various formats to WAV using ffmpeg.
    
    Args:
        audio_data: Input audio bytes
        input_format: Input format hint (webm, mp3, ogg, etc.)
    
    Returns:
        WAV audio bytes
    """
    import subprocess
    
    with tempfile.NamedTemporaryFile(suffix=f'.{input_format}', delete=False) as input_file:
        input_file.write(audio_data)
        input_path = input_file.name
    
    output_path = input_path.rsplit('.', 1)[0] + '.wav'
    
    try:
        # Convert to 16kHz mono WAV
        result = subprocess.run([
            'ffmpeg', '-y', '-i', input_path,
            '-ar', '16000',  # 16kHz sample rate
            '-ac', '1',      # Mono
            '-f', 'wav',
            output_path
        ], capture_output=True, timeout=30)
        
        if result.returncode != 0:
            logger.warning(f"FFmpeg conversion warning: {result.stderr.decode()[:200]}")
        
        with open(output_path, 'rb') as f:
            wav_data = f.read()
        
        return wav_data
    except Exception as e:
        logger.error(f"Audio conversion error: {e}")
        return audio_data  # Return original if conversion fails
    finally:
        # Cleanup temp files
        for path in [input_path, output_path]:
            if os.path.exists(path):
                try:
                    os.remove(path)
                except:
                    pass

def transcribe_audio_chunk(audio_data: bytes, language: str = None, input_format: str = 'wav') -> Dict:
    """
    Transcribe an audio chunk using faster-whisper.
    
    Args:
        audio_data: Raw audio bytes (various formats supported)
        language: Optional language hint for better accuracy
        input_format: Audio format hint (wav, webm, mp3, etc.)
    
    Returns:
        Dict containing transcription results and metadata
    """
    start_time = time.time()
    
    # Convert to WAV if needed
    if input_format and input_format.lower() != 'wav':
        logger.debug(f"Converting audio from {input_format} to WAV")
        audio_data = convert_audio_to_wav(audio_data, input_format)
    
    # Write audio to temporary file (faster-whisper requires file path)
    with tempfile.NamedTemporaryFile(suffix=".wav", delete=False) as tmp_file:
        tmp_file.write(audio_data)
        tmp_path = tmp_file.name
    
    try:
        # Transcribe with language detection if not specified
        segments, info = whisper_model.transcribe(
            tmp_path,
            language=language,
            beam_size=5,
            vad_filter=True,  # Voice Activity Detection for cleaner output
            vad_parameters={
                "threshold": 0.5,
                "min_speech_duration_ms": 250,
                "min_silence_duration_ms": 100
            }
        )
        
        # Collect segments
        results = []
        full_text = []
        
        for segment in segments:
            results.append({
                "start": round(segment.start, 3),
                "end": round(segment.end, 3),
                "text": segment.text.strip(),
                "confidence": round(segment.avg_logprob, 3) if hasattr(segment, 'avg_logprob') else None
            })
            full_text.append(segment.text.strip())
        
        processing_time = time.time() - start_time
        
        return {
            "success": True,
            "detected_language": info.language,
            "language_probability": round(info.language_probability, 3),
            "segments": results,
            "full_text": " ".join(full_text),
            "processing_time_ms": round(processing_time * 1000, 2)
        }
        
    except Exception as e:
        logger.error(f"Transcription error: {e}")
        return {
            "success": False,
            "error": str(e)
        }
    finally:
        # Cleanup temp file
        if os.path.exists(tmp_path):
            os.remove(tmp_path)

def create_meeting_event(
    event_type: str,
    meeting_id: str,
    payload: Dict,
    participant_id: str = None
) -> Dict:
    """
    Create a structured meeting event for AI note-takers.
    
    Event types:
    - meeting.started
    - meeting.ended
    - participant.joined
    - participant.left
    - transcription.segment
    - transcription.final
    - translation.available
    """
    event = {
        "event_type": event_type,
        "meeting_id": meeting_id,
        "timestamp": datetime.utcnow().isoformat() + "Z",
        "payload": payload
    }
    
    if participant_id:
        event["participant_id"] = participant_id
    
    return event

# -----------------------------
# REST API ENDPOINTS
# -----------------------------

@app.route("/health", methods=["GET"])
def health_check():
    """Health check endpoint for container orchestration."""
    return jsonify({
        "status": "healthy",
        "service": "transcription",
        "model": WHISPER_MODEL,
        "active_sessions": len(active_sessions),
        "translation_pairs": len(installed_languages)
    })

@app.route("/transcribe", methods=["POST"])
def transcribe_endpoint():
    """
    Synchronous transcription endpoint for single audio files.
    
    Expects:
        - audio: Audio file (multipart/form-data)
        - language: Optional language hint (form field)
    
    Returns:
        JSON with transcription results
    """
    if "audio" not in request.files:
        return jsonify({"error": "No audio file provided"}), 400
    
    audio_file = request.files["audio"]
    language_hint = request.form.get("language", None)
    
    # Read audio data
    audio_data = audio_file.read()
    
    # Transcribe
    result = transcribe_audio_chunk(audio_data, language_hint)
    
    if result["success"]:
        return jsonify(result)
    else:
        return jsonify(result), 500

@app.route("/translate", methods=["POST"])
def translate_endpoint():
    """
    Translate text between languages.
    
    Expects JSON:
        - text: Text to translate
        - from_lang: Source language code
        - to_lang: Target language code
    """
    data = request.json
    
    if not all(k in data for k in ["text", "from_lang", "to_lang"]):
        return jsonify({"error": "Missing required fields"}), 400
    
    translated = translate_text(data["text"], data["from_lang"], data["to_lang"])
    
    if translated:
        return jsonify({
            "original": data["text"],
            "translated": translated,
            "from_lang": data["from_lang"],
            "to_lang": data["to_lang"]
        })
    else:
        return jsonify({"error": "Translation not available for this language pair"}), 400

@app.route("/languages", methods=["GET"])
def list_languages():
    """List available translation language pairs."""
    pairs = []
    for key in installed_languages:
        from_code, to_code = key.split("->")
        pairs.append({"from": from_code, "to": to_code})
    
    return jsonify({
        "available_pairs": pairs,
        "count": len(pairs)
    })

@app.route("/session/<meeting_id>", methods=["POST"])
def create_session(meeting_id: str):
    """Create or get a meeting session."""
    config = request.json or {}
    session = get_or_create_session(meeting_id, config)
    
    return jsonify({
        "meeting_id": session.meeting_id,
        "created_at": session.created_at,
        "target_languages": list(session.target_languages)
    })

@app.route("/session/<meeting_id>", methods=["DELETE"])
def delete_session(meeting_id: str):
    """End a meeting session."""
    summary = end_session(meeting_id)
    
    if summary:
        return jsonify(summary)
    else:
        return jsonify({"error": "Session not found"}), 404

# -----------------------------
# WEBSOCKET HANDLERS
# -----------------------------

@socketio.on("connect")
def handle_connect():
    """Handle new WebSocket connection."""
    logger.info(f"Client connected: {request.sid}")
    emit("status", {
        "connected": True,
        "service": "transcription",
        "capabilities": ["transcribe", "translate", "stream"]
    })

@socketio.on("disconnect")
def handle_disconnect():
    """Handle WebSocket disconnection."""
    logger.info(f"Client disconnected: {request.sid}")

@socketio.on("join_meeting")
def handle_join_meeting(data):
    """
    Join a meeting room for transcription updates.
    
    Expects:
        - meeting_id: Unique meeting identifier
        - participant_id: Unique participant identifier
        - name: Display name
        - language: Preferred language code
        - target_language: Optional translation target language
    """
    meeting_id = data.get("meeting_id")
    participant_id = data.get("participant_id")
    name = data.get("name", "Anonymous")
    language = data.get("language", "en")
    target_language = data.get("target_language")
    
    if not meeting_id:
        emit("error", {"message": "meeting_id required"})
        return
    
    # Join the Socket.IO room for this meeting
    join_room(meeting_id)
    
    # Get or create meeting session
    config = {}
    if target_language:
        config['target_languages'] = [target_language]
    session = get_or_create_session(meeting_id, config)
    
    # Add target language if specified
    if target_language and target_language not in session.target_languages:
        session.target_languages.add(target_language)
    
    participant = session.add_participant(participant_id, name, language)
    
    # Emit participant joined event to room
    event = create_meeting_event(
        "participant.joined",
        meeting_id,
        {"participant": participant},
        participant_id
    )
    socketio.emit("meeting_event", event, room=meeting_id)
    
    # Confirm join to the client
    emit("joined", {
        "meeting_id": meeting_id,
        "participant_id": participant_id,
        "participants": list(session.participants.values()),
        "target_languages": list(session.target_languages)
    })

@socketio.on("leave_meeting")
def handle_leave_meeting(data):
    """Handle participant leaving a meeting."""
    meeting_id = data.get("meeting_id")
    participant_id = data.get("participant_id")
    
    if meeting_id in active_sessions:
        session = active_sessions[meeting_id]
        participant = session.participants.get(participant_id)
        
        if participant:
            session.remove_participant(participant_id)
            
            event = create_meeting_event(
                "participant.left",
                meeting_id,
                {"participant": participant},
                participant_id
            )
            socketio.emit("meeting_event", event, room=meeting_id)
    
    leave_room(meeting_id)
    emit("left", {"meeting_id": meeting_id})

@socketio.on("audio_chunk")
def handle_audio_chunk(data):
    """
    Handle incoming audio chunk for real-time transcription.
    
    This is the main entry point for streaming audio from Jigasi
    or any WebRTC audio source.
    
    Expects:
        - meeting_id: Meeting identifier
        - participant_id: Speaker identifier
        - audio: Base64 encoded audio data
        - format: Audio format (e.g., 'wav', 'webm', 'pcm')
        - sample_rate: Audio sample rate
        - target_language: Optional specific translation target
    """
    import base64
    
    meeting_id = data.get("meeting_id")
    participant_id = data.get("participant_id")
    audio_b64 = data.get("audio")
    audio_format = data.get("format", "wav")
    target_language = data.get("target_language")
    
    if not all([meeting_id, participant_id, audio_b64]):
        emit("error", {"message": "Missing required fields"})
        return
    
    # Decode audio
    try:
        audio_data = base64.b64decode(audio_b64)
    except Exception as e:
        emit("error", {"message": f"Invalid audio data: {e}"})
        return
    
    # Get or create session (auto-create if not exists)
    session = get_or_create_session(meeting_id)
    
    # Add participant if not exists
    if participant_id not in session.participants:
        session.add_participant(participant_id, "Speaker", "en")
    
    participant = session.participants.get(participant_id, {})
    speaker_name = participant.get("name", "Unknown")
    
    # Transcribe the audio chunk with format hint
    result = transcribe_audio_chunk(audio_data, input_format=audio_format)
    
    if result["success"] and result["full_text"].strip():
        segment_id = session.get_next_segment_id()
        detected_lang = result["detected_language"]
        
        # Create base transcription segment
        transcript_segment = {
            "segment_id": segment_id,
            "speaker_id": participant_id,
            "speaker_name": speaker_name,
            "text": result["full_text"],
            "language": detected_lang,
            "confidence": result.get("language_probability", 0),
            "timing": result["segments"],
            "processing_time_ms": result["processing_time_ms"]
        }
        
        # Add translation if target language specified
        translation = None
        effective_target = target_language
        if not effective_target and session.target_languages:
            effective_target = next(iter(session.target_languages), None)
        
        if effective_target and effective_target != detected_lang:
            translation = translate_text(result["full_text"], detected_lang, effective_target)
            if translation:
                transcript_segment["translation"] = translation
                transcript_segment["target_language"] = effective_target
        
        # Store in session
        session.transcript_segments.append(transcript_segment)
        
        # Emit directly to the sender first (faster feedback)
        emit("transcription", transcript_segment)
        
        # Emit transcription event to entire room
        event = create_meeting_event(
            "transcription.segment",
            meeting_id,
            transcript_segment,
            participant_id
        )
        socketio.emit("meeting_event", event, room=meeting_id)
        
        # Forward to AI Gateway
        try:
            import requests
            requests.post(
                f"{AI_GATEWAY_URL}/event",
                json=event,
                timeout=2
            )
        except Exception as e:
            logger.debug(f"AI Gateway forward: {e}")
        
        # Generate additional translations for other target languages
        for other_target in session.target_languages:
            if other_target != detected_lang and other_target != effective_target:
                other_translation = translate_text(result["full_text"], detected_lang, other_target)
                
                if other_translation:
                    translation_event = create_meeting_event(
                        "translation.available",
                        meeting_id,
                        {
                            "segment_id": segment_id,
                            "original_text": result["full_text"],
                            "translated_text": other_translation,
                            "from_language": detected_lang,
                            "to_language": other_target
                        },
                        participant_id
                    )
                    socketio.emit("meeting_event", translation_event, room=meeting_id)
        
        logger.info(f"Transcribed: '{result['full_text'][:50]}...' [{detected_lang}]")

@socketio.on("request_translation")
def handle_translation_request(data):
    """
    Handle on-demand translation request.
    
    Expects:
        - text: Text to translate
        - from_lang: Source language
        - to_lang: Target language
        - meeting_id: Optional meeting context
    """
    text = data.get("text")
    from_lang = data.get("from_lang")
    to_lang = data.get("to_lang")
    
    if not all([text, from_lang, to_lang]):
        emit("error", {"message": "Missing required fields"})
        return
    
    translated = translate_text(text, from_lang, to_lang)
    
    emit("translation_result", {
        "original": text,
        "translated": translated,
        "from_lang": from_lang,
        "to_lang": to_lang,
        "success": translated is not None
    })

# -----------------------------
# JIGASI AUDIO BRIDGE ENDPOINT
# -----------------------------

@app.route("/jigasi/audio", methods=["POST"])
def jigasi_audio_webhook():
    """
    Webhook endpoint for Jigasi audio streaming.
    
    Jigasi can be configured to POST audio chunks to this endpoint.
    This bridges Jitsi Meet conferences to our transcription pipeline.
    
    Expected headers:
        - X-Meeting-ID: Jitsi room name
        - X-Participant-ID: Jigasi participant identifier
        - Content-Type: audio/wav or audio/pcm
    
    Body: Raw audio bytes
    """
    meeting_id = request.headers.get("X-Meeting-ID")
    participant_id = request.headers.get("X-Participant-ID", "jigasi")
    
    if not meeting_id:
        return jsonify({"error": "X-Meeting-ID header required"}), 400
    
    audio_data = request.data
    
    if len(audio_data) < 1000:
        # Too small, likely silence or partial chunk
        return jsonify({"status": "skipped", "reason": "chunk too small"})
    
    # Ensure session exists
    session = get_or_create_session(meeting_id)
    
    # Transcribe
    result = transcribe_audio_chunk(audio_data)
    
    if result["success"] and result["full_text"].strip():
        segment_id = session.get_next_segment_id()
        
        transcript_segment = {
            "segment_id": segment_id,
            "speaker_id": participant_id,
            "speaker_name": "Conference Audio",
            "text": result["full_text"],
            "language": result["detected_language"],
            "timing": result["segments"]
        }
        
        session.transcript_segments.append(transcript_segment)
        
        # Emit to WebSocket room
        event = create_meeting_event(
            "transcription.segment",
            meeting_id,
            transcript_segment,
            participant_id
        )
        socketio.emit("meeting_event", event, room=meeting_id)
        
        # Forward to AI Gateway
        try:
            import requests
            requests.post(
                f"{AI_GATEWAY_URL}/event",
                json=event,
                timeout=5
            )
        except Exception as e:
            logger.warning(f"Failed to forward to AI Gateway: {e}")
        
        return jsonify({
            "status": "transcribed",
            "segment_id": segment_id,
            "text": result["full_text"]
        })
    
    return jsonify({"status": "no_speech"})

# -----------------------------
# STARTUP
# -----------------------------

def startup_tasks():
    """Run initialization tasks."""
    try:
        initialize_translation_packages()
    except Exception as e:
        logger.warning(f"Translation package init failed: {e}")
        logger.info("Translation will be unavailable until packages are installed")

if __name__ == "__main__":
    # Run startup tasks in background to not block server start
    startup_thread = threading.Thread(target=startup_tasks, daemon=True)
    startup_thread.start()
    
    logger.info("Starting Transcription Service on port 9000")
    socketio.run(
        app,
        host="0.0.0.0",
        port=9000,
        debug=os.environ.get("DEBUG", "false").lower() == "true",
        allow_unsafe_werkzeug=True
    )
