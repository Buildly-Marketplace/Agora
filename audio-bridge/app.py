"""
Jigasi Audio Bridge for Agora Video Conferencing Platform

This service acts as a bridge between Jigasi (Jitsi's SIP gateway)
and our transcription pipeline. It:

1. Connects to Jigasi via SIP/RTP to receive conference audio
2. Buffers and chunks audio for optimal transcription
3. Forwards audio chunks to the transcription service
4. Handles speaker diarization hints from Jigasi

In a production setup, this would integrate with Jigasi's
transcription API directly. This implementation provides
a standalone bridge for development and testing.

Flow:
  Jitsi Meet → Jigasi → Audio Bridge → Transcription Service → AI Gateway
"""

import os
import io
import time
import wave
import queue
import struct
import socket
import logging
import threading
from datetime import datetime
from typing import Dict, Optional

import requests
from flask import Flask, request, jsonify
from flask_socketio import SocketIO, emit

# -----------------------------
# CONFIGURATION
# -----------------------------

logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)

# Service endpoints
TRANSCRIPTION_URL = os.environ.get("TRANSCRIPTION_URL", "http://transcription:9000")
AI_GATEWAY_URL = os.environ.get("AI_GATEWAY_URL", "http://ai-gateway:9100")

# Audio configuration
SAMPLE_RATE = int(os.environ.get("SAMPLE_RATE", "16000"))
CHANNELS = int(os.environ.get("CHANNELS", "1"))
SAMPLE_WIDTH = 2  # 16-bit audio

# Chunking configuration (how much audio to buffer before transcription)
CHUNK_DURATION_MS = int(os.environ.get("CHUNK_DURATION_MS", "5000"))  # 5 seconds
CHUNK_SAMPLES = int(SAMPLE_RATE * CHUNK_DURATION_MS / 1000)

# RTP listener configuration (for receiving audio from Jigasi)
RTP_LISTEN_PORT = int(os.environ.get("RTP_LISTEN_PORT", "5004"))

# -----------------------------
# FLASK SETUP
# -----------------------------

app = Flask(__name__)
app.config['SECRET_KEY'] = os.environ.get("SECRET_KEY", "agora-bridge-secret")

socketio = SocketIO(
    app,
    cors_allowed_origins="*",
    async_mode='threading'
)

# -----------------------------
# AUDIO BUFFER MANAGEMENT
# -----------------------------

class AudioBuffer:
    """
    Manages audio buffering for a single meeting/stream.
    
    Collects audio samples and emits chunks when the buffer
    reaches the configured duration.
    """
    
    def __init__(
        self,
        meeting_id: str,
        participant_id: str = "conference",
        sample_rate: int = SAMPLE_RATE,
        chunk_samples: int = CHUNK_SAMPLES
    ):
        self.meeting_id = meeting_id
        self.participant_id = participant_id
        self.sample_rate = sample_rate
        self.chunk_samples = chunk_samples
        
        # Audio sample buffer
        self.buffer = io.BytesIO()
        self.samples_collected = 0
        
        # Callback for when chunk is ready
        self.on_chunk_ready = None
        
        # Statistics
        self.chunks_emitted = 0
        self.created_at = datetime.utcnow()
        
        logger.info(f"Audio buffer created for meeting {meeting_id}")
    
    def add_samples(self, audio_data: bytes):
        """Add audio samples to the buffer."""
        self.buffer.write(audio_data)
        self.samples_collected += len(audio_data) // SAMPLE_WIDTH
        
        # Check if we have enough for a chunk
        if self.samples_collected >= self.chunk_samples:
            self._emit_chunk()
    
    def _emit_chunk(self):
        """Package buffer as WAV and emit for transcription."""
        # Get buffer contents
        self.buffer.seek(0)
        raw_audio = self.buffer.read()
        
        # Create WAV file in memory
        wav_buffer = io.BytesIO()
        with wave.open(wav_buffer, 'wb') as wav_file:
            wav_file.setnchannels(CHANNELS)
            wav_file.setsampwidth(SAMPLE_WIDTH)
            wav_file.setframerate(self.sample_rate)
            wav_file.writeframes(raw_audio)
        
        wav_data = wav_buffer.getvalue()
        
        # Reset buffer
        self.buffer = io.BytesIO()
        self.samples_collected = 0
        self.chunks_emitted += 1
        
        # Call handler
        if self.on_chunk_ready:
            self.on_chunk_ready(
                self.meeting_id,
                self.participant_id,
                wav_data
            )
    
    def flush(self):
        """Force emit any remaining audio in buffer."""
        if self.samples_collected > 0:
            self._emit_chunk()

# Active audio buffers by meeting ID
audio_buffers: Dict[str, AudioBuffer] = {}

def get_or_create_buffer(meeting_id: str, participant_id: str = "conference") -> AudioBuffer:
    """Get existing buffer or create new one for a meeting."""
    key = f"{meeting_id}:{participant_id}"
    
    if key not in audio_buffers:
        buffer = AudioBuffer(meeting_id, participant_id)
        buffer.on_chunk_ready = send_to_transcription
        audio_buffers[key] = buffer
    
    return audio_buffers[key]

def remove_buffer(meeting_id: str, participant_id: str = "conference"):
    """Remove and flush a buffer."""
    key = f"{meeting_id}:{participant_id}"
    
    if key in audio_buffers:
        audio_buffers[key].flush()
        del audio_buffers[key]
        logger.info(f"Buffer removed for {meeting_id}:{participant_id}")

# -----------------------------
# TRANSCRIPTION INTEGRATION
# -----------------------------

def send_to_transcription(meeting_id: str, participant_id: str, audio_data: bytes):
    """
    Send audio chunk to transcription service.
    
    Uses the Jigasi webhook endpoint on the transcription service.
    """
    try:
        response = requests.post(
            f"{TRANSCRIPTION_URL}/jigasi/audio",
            data=audio_data,
            headers={
                "Content-Type": "audio/wav",
                "X-Meeting-ID": meeting_id,
                "X-Participant-ID": participant_id
            },
            timeout=30
        )
        
        if response.status_code == 200:
            result = response.json()
            logger.debug(f"Transcription result for {meeting_id}: {result.get('status')}")
        else:
            logger.warning(f"Transcription failed: {response.status_code}")
            
    except requests.RequestException as e:
        logger.error(f"Failed to send to transcription: {e}")

# -----------------------------
# RTP AUDIO RECEIVER
# -----------------------------

class RTPReceiver:
    """
    Receives RTP audio packets from Jigasi.
    
    Jigasi can be configured to send conference audio via RTP.
    This receiver extracts the audio payload and feeds it to the buffer.
    
    RTP Packet Structure (simplified):
    - Bytes 0-1: Version, Padding, Extension, CSRC count, Marker, Payload Type
    - Bytes 2-3: Sequence Number
    - Bytes 4-7: Timestamp
    - Bytes 8-11: SSRC
    - Bytes 12+: Payload (audio data)
    """
    
    RTP_HEADER_SIZE = 12
    
    def __init__(self, port: int = RTP_LISTEN_PORT):
        self.port = port
        self.socket = None
        self.running = False
        self.thread = None
        
        # Map SSRC to meeting info
        self.ssrc_map: Dict[int, Dict] = {}
    
    def register_stream(self, ssrc: int, meeting_id: str, participant_id: str = "conference"):
        """Register an SSRC with meeting info."""
        self.ssrc_map[ssrc] = {
            "meeting_id": meeting_id,
            "participant_id": participant_id
        }
        logger.info(f"Registered SSRC {ssrc} for meeting {meeting_id}")
    
    def start(self):
        """Start the RTP receiver."""
        if self.running:
            return
        
        self.socket = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        self.socket.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        self.socket.bind(('0.0.0.0', self.port))
        self.socket.settimeout(1.0)
        
        self.running = True
        self.thread = threading.Thread(target=self._receive_loop, daemon=True)
        self.thread.start()
        
        logger.info(f"RTP receiver started on port {self.port}")
    
    def stop(self):
        """Stop the RTP receiver."""
        self.running = False
        if self.thread:
            self.thread.join(timeout=5)
        if self.socket:
            self.socket.close()
        logger.info("RTP receiver stopped")
    
    def _receive_loop(self):
        """Main receive loop for RTP packets."""
        while self.running:
            try:
                data, addr = self.socket.recvfrom(65535)
                self._process_packet(data)
            except socket.timeout:
                continue
            except Exception as e:
                if self.running:
                    logger.error(f"RTP receive error: {e}")
    
    def _process_packet(self, data: bytes):
        """Process a received RTP packet."""
        if len(data) < self.RTP_HEADER_SIZE:
            return
        
        # Extract SSRC (bytes 8-11)
        ssrc = struct.unpack('>I', data[8:12])[0]
        
        # Get meeting info for this SSRC
        stream_info = self.ssrc_map.get(ssrc)
        if not stream_info:
            # Unknown stream, could auto-register or ignore
            logger.debug(f"Received packet from unknown SSRC: {ssrc}")
            return
        
        # Extract audio payload
        audio_payload = data[self.RTP_HEADER_SIZE:]
        
        # Add to appropriate buffer
        buffer = get_or_create_buffer(
            stream_info["meeting_id"],
            stream_info["participant_id"]
        )
        buffer.add_samples(audio_payload)

# Global RTP receiver instance
rtp_receiver = RTPReceiver()

# -----------------------------
# REST API ENDPOINTS
# -----------------------------

@app.route("/health", methods=["GET"])
def health_check():
    """Health check endpoint."""
    return jsonify({
        "status": "healthy",
        "service": "audio-bridge",
        "active_buffers": len(audio_buffers),
        "rtp_receiver": "running" if rtp_receiver.running else "stopped"
    })

@app.route("/stream/register", methods=["POST"])
def register_stream():
    """
    Register an audio stream for a meeting.
    
    Called by Jigasi or the Jitsi infrastructure when a new
    audio stream starts.
    
    Expected JSON:
        - meeting_id: Jitsi room name
        - ssrc: RTP SSRC identifier (optional, for RTP streams)
        - participant_id: Speaker identifier (optional)
    """
    data = request.json or {}
    meeting_id = data.get("meeting_id")
    
    if not meeting_id:
        return jsonify({"error": "meeting_id required"}), 400
    
    ssrc = data.get("ssrc")
    participant_id = data.get("participant_id", "conference")
    
    # Create buffer for this stream
    buffer = get_or_create_buffer(meeting_id, participant_id)
    
    # Register SSRC if provided
    if ssrc:
        rtp_receiver.register_stream(ssrc, meeting_id, participant_id)
    
    # Notify AI Gateway that stream started
    try:
        requests.post(
            f"{AI_GATEWAY_URL}/event",
            json={
                "event_type": "stream.started",
                "meeting_id": meeting_id,
                "timestamp": datetime.utcnow().isoformat() + "Z",
                "payload": {
                    "participant_id": participant_id,
                    "ssrc": ssrc
                }
            },
            timeout=5
        )
    except requests.RequestException as e:
        logger.warning(f"Failed to notify AI Gateway: {e}")
    
    return jsonify({
        "status": "registered",
        "meeting_id": meeting_id,
        "participant_id": participant_id
    })

@app.route("/stream/unregister", methods=["POST"])
def unregister_stream():
    """
    Unregister an audio stream.
    
    Called when a meeting ends or participant leaves.
    """
    data = request.json or {}
    meeting_id = data.get("meeting_id")
    participant_id = data.get("participant_id", "conference")
    
    if not meeting_id:
        return jsonify({"error": "meeting_id required"}), 400
    
    # Flush and remove buffer
    remove_buffer(meeting_id, participant_id)
    
    return jsonify({
        "status": "unregistered",
        "meeting_id": meeting_id
    })

@app.route("/audio/push", methods=["POST"])
def push_audio():
    """
    HTTP endpoint for pushing audio chunks.
    
    Alternative to RTP for environments where UDP is not available.
    Jigasi or other components can POST audio data here.
    
    Expected:
        Headers:
            - X-Meeting-ID: Meeting identifier
            - X-Participant-ID: Speaker identifier (optional)
            - Content-Type: audio/wav, audio/pcm, or audio/raw
        
        Body: Raw audio bytes
    """
    meeting_id = request.headers.get("X-Meeting-ID")
    participant_id = request.headers.get("X-Participant-ID", "conference")
    
    if not meeting_id:
        return jsonify({"error": "X-Meeting-ID header required"}), 400
    
    audio_data = request.data
    
    if len(audio_data) == 0:
        return jsonify({"error": "No audio data"}), 400
    
    # Get or create buffer and add audio
    buffer = get_or_create_buffer(meeting_id, participant_id)
    buffer.add_samples(audio_data)
    
    return jsonify({
        "status": "received",
        "bytes": len(audio_data),
        "samples": len(audio_data) // SAMPLE_WIDTH
    })

@app.route("/status/<meeting_id>", methods=["GET"])
def get_status(meeting_id: str):
    """Get buffer status for a meeting."""
    buffers = {
        k: {
            "participant_id": v.participant_id,
            "samples_buffered": v.samples_collected,
            "chunks_emitted": v.chunks_emitted,
            "created_at": v.created_at.isoformat()
        }
        for k, v in audio_buffers.items()
        if k.startswith(f"{meeting_id}:")
    }
    
    return jsonify({
        "meeting_id": meeting_id,
        "buffers": buffers,
        "buffer_count": len(buffers)
    })

# -----------------------------
# WEBSOCKET HANDLERS
# -----------------------------

@socketio.on("connect")
def handle_connect():
    """Handle WebSocket connection."""
    logger.info(f"Client connected: {request.sid}")
    emit("status", {"connected": True, "service": "audio-bridge"})

@socketio.on("audio_stream")
def handle_audio_stream(data):
    """
    Handle streaming audio via WebSocket.
    
    Expects:
        - meeting_id: Meeting identifier
        - participant_id: Speaker identifier
        - audio: Base64 encoded audio chunk
    """
    import base64
    
    meeting_id = data.get("meeting_id")
    participant_id = data.get("participant_id", "conference")
    audio_b64 = data.get("audio")
    
    if not meeting_id or not audio_b64:
        emit("error", {"message": "meeting_id and audio required"})
        return
    
    try:
        audio_data = base64.b64decode(audio_b64)
        buffer = get_or_create_buffer(meeting_id, participant_id)
        buffer.add_samples(audio_data)
        
        emit("audio_ack", {
            "bytes_received": len(audio_data),
            "buffer_samples": buffer.samples_collected
        })
    except Exception as e:
        emit("error", {"message": str(e)})

# -----------------------------
# STARTUP
# -----------------------------

def startup():
    """Initialize services on startup."""
    # Start RTP receiver
    try:
        rtp_receiver.start()
    except Exception as e:
        logger.warning(f"Failed to start RTP receiver: {e}")
        logger.info("RTP audio streaming will be unavailable")

if __name__ == "__main__":
    # Run startup in background
    startup_thread = threading.Thread(target=startup, daemon=True)
    startup_thread.start()
    
    logger.info("Starting Audio Bridge on port 9001")
    socketio.run(
        app,
        host="0.0.0.0",
        port=9001,
        debug=os.environ.get("DEBUG", "false").lower() == "true",
        allow_unsafe_werkzeug=True
    )
