# Agora - Multilingual Video Conferencing Platform

A self-hosted, open-source video conferencing platform with real-time transcription and translation capabilities.

## 🏗️ Architecture

```
┌─────────────────────────────────────────────────────────────────────────────┐
│                              AGORA PLATFORM                                  │
├─────────────────────────────────────────────────────────────────────────────┤
│                                                                              │
│  ┌──────────────┐     ┌──────────────┐     ┌───────────────────────────┐   │
│  │  Jitsi Meet  │────▶│    Jigasi    │────▶│     Audio Bridge          │   │
│  │   (WebRTC)   │     │ (SIP Gateway)│     │  • Buffer audio chunks    │   │
│  │              │     │              │     │  • Forward to transcribe  │   │
│  └──────────────┘     └──────────────┘     └───────────┬───────────────┘   │
│        │                                                │                    │
│        │ Video/Audio                                    │ Audio Chunks       │
│        ▼                                                ▼                    │
│  ┌──────────────┐                           ┌───────────────────────────┐   │
│  │     JVB      │                           │  Transcription Service    │   │
│  │ (Video Bridge│                           │  • faster-whisper         │   │
│  └──────────────┘                           │  • Language detection     │   │
│                                             │  • Argos Translate        │   │
│                                             └───────────┬───────────────┘   │
│                                                         │                    │
│                                                         │ Meeting Events     │
│                                                         ▼                    │
│                                             ┌───────────────────────────┐   │
│                                             │      AI Gateway           │   │
│                                             │  • Event aggregation      │   │
│     ┌───────────────────────────────────────│  • WebSocket streaming    │   │
│     │                                       │  • REST API               │   │
│     │                                       │  • Webhook forwarding     │   │
│     │                                       └───────────────────────────┘   │
│     │                                                   │                    │
└─────┼───────────────────────────────────────────────────┼────────────────────┘
      │                                                   │
      ▼                                                   ▼
┌──────────────┐                               ┌───────────────────────────┐
│   Browsers   │                               │   AI Note-Takers /        │
│   Clients    │                               │   External Integrations   │
└──────────────┘                               └───────────────────────────┘
```

## 🚀 Quick Start

### Prerequisites

- Docker and Docker Compose
- 4GB+ RAM (for Whisper model)
- Linux host (recommended)

### Setup

1. **Clone and configure:**
   ```bash
   cd Agora
   cp .env.example .env
   # Edit .env with your settings
   ```

2. **Create Jitsi config directories:**
   ```bash
   mkdir -p jitsi-config/{web,prosody,jicofo,jvb,jigasi}
   ```

3. **Start services:**
   ```bash
   docker-compose up -d
   ```

4. **Access:**
   - Jitsi Meet: http://localhost
   - AI Gateway: http://localhost:9100
   - Transcription: http://localhost:9000

## 📡 Services

### Transcription Service (Port 9000)

Real-time audio transcription using faster-whisper with offline translation via Argos Translate.

#### REST API

| Endpoint | Method | Description |
|----------|--------|-------------|
| `/health` | GET | Health check |
| `/transcribe` | POST | Transcribe audio file |
| `/translate` | POST | Translate text |
| `/languages` | GET | List available translation pairs |
| `/session/{id}` | POST | Create meeting session |
| `/session/{id}` | DELETE | End meeting session |

#### WebSocket Events

Connect to `ws://localhost:9000` for real-time updates.

**Client → Server:**
```javascript
// Join a meeting
socket.emit('join_meeting', {
    meeting_id: 'my-room',
    participant_id: 'user-123',
    name: 'John Doe',
    language: 'en'
});

// Send audio chunk
socket.emit('audio_chunk', {
    meeting_id: 'my-room',
    participant_id: 'user-123',
    audio: '<base64-encoded-audio>'
});

// Request translation
socket.emit('request_translation', {
    text: 'Hello world',
    from_lang: 'en',
    to_lang: 'es'
});
```

**Server → Client:**
```javascript
// Transcription segment
{
    "event_type": "transcription.segment",
    "meeting_id": "my-room",
    "timestamp": "2025-01-19T12:00:00Z",
    "payload": {
        "segment_id": 1,
        "speaker_id": "user-123",
        "speaker_name": "John Doe",
        "text": "Hello everyone",
        "language": "en",
        "confidence": 0.95
    }
}

// Translation available
{
    "event_type": "translation.available",
    "meeting_id": "my-room",
    "payload": {
        "segment_id": 1,
        "original_text": "Hello everyone",
        "translated_text": "Hola a todos",
        "from_language": "en",
        "to_language": "es"
    }
}
```

### AI Gateway (Port 9100)

Central hub for meeting events, designed for AI note-takers and integrations.

#### REST API

| Endpoint | Method | Description |
|----------|--------|-------------|
| `/health` | GET | Health check |
| `/event` | POST | Ingest meeting event |
| `/events/{meeting_id}` | GET | Get meeting events |
| `/transcript/{meeting_id}` | GET | Get meeting transcript |
| `/transcript/{meeting_id}/text` | GET | Get plain text transcript |
| `/meeting/{meeting_id}` | GET | Get meeting metadata |
| `/meeting/{meeting_id}/end` | POST | End meeting |
| `/meetings` | GET | List all meetings |
| `/webhook/{meeting_id}` | POST | Register webhook |
| `/stream/{meeting_id}` | GET | Server-Sent Events stream |
| `/notes/{meeting_id}/context` | GET | AI-ready meeting context |
| `/notes/{meeting_id}/prompt` | GET | LLM prompt for summarization |

#### WebSocket Events

Connect to `ws://localhost:9100` for real-time meeting events.

```javascript
// Subscribe to meeting
socket.emit('subscribe', { meeting_id: 'my-room', replay: true });

// Subscribe to all meetings (admin)
socket.emit('subscribe_global');

// Receive events
socket.on('meeting_event', (event) => {
    console.log(event.event_type, event.payload);
});
```

### Audio Bridge (Port 9001)

Bridges Jigasi audio to the transcription pipeline.

| Endpoint | Method | Description |
|----------|--------|-------------|
| `/health` | GET | Health check |
| `/stream/register` | POST | Register audio stream |
| `/stream/unregister` | POST | Unregister stream |
| `/audio/push` | POST | Push audio chunk |
| `/status/{meeting_id}` | GET | Get buffer status |

## 📋 Event Types

| Event | Description |
|-------|-------------|
| `meeting.started` | Meeting created |
| `meeting.ended` | Meeting ended |
| `participant.joined` | Participant joined |
| `participant.left` | Participant left |
| `transcription.segment` | New transcription |
| `translation.available` | Translation ready |
| `stream.started` | Audio stream started |

## 🔧 Configuration

### Environment Variables

| Variable | Default | Description |
|----------|---------|-------------|
| `WHISPER_MODEL` | `small` | Whisper model size |
| `MODEL_DEVICE` | `cpu` | `cpu` or `cuda` |
| `COMPUTE_TYPE` | `int8` | Model compute type |
| `CHUNK_DURATION_MS` | `5000` | Audio chunk duration |
| `SAMPLE_RATE` | `16000` | Audio sample rate |

### Whisper Models

| Model | Size | VRAM | Speed | Accuracy |
|-------|------|------|-------|----------|
| tiny | 75MB | ~1GB | Fastest | Lower |
| base | 142MB | ~1GB | Fast | Good |
| small | 466MB | ~2GB | Medium | Better |
| medium | 1.5GB | ~5GB | Slower | High |
| large-v3 | 3GB | ~10GB | Slowest | Best |

### Translation Languages

Pre-installed language pairs (English ↔):
- Spanish, French, German, Portuguese
- Chinese, Japanese, Korean
- Arabic, Russian

## 📁 Project Structure

```
Agora/
├── docker-compose.yml      # Service orchestration
├── .env.example            # Environment template
├── ai-gateway/
│   ├── Dockerfile
│   └── app.py              # Event hub service
├── transcription/
│   ├── Dockerfile
│   └── app.py              # Whisper + Argos service
├── audio-bridge/
│   ├── Dockerfile
│   └── app.py              # Audio buffer/forward
├── jitsi-config/           # Jitsi configuration
│   ├── web/
│   ├── prosody/
│   ├── jicofo/
│   ├── jvb/
│   └── jigasi/
└── examples/
    ├── client_example.py   # Basic client
    └── note_taker_example.py
```

## 🧪 Testing

### Test Transcription
```bash
# Upload audio file
curl -X POST http://localhost:9000/transcribe \
  -F "audio=@test.wav"
```

### Test Translation
```bash
curl -X POST http://localhost:9000/translate \
  -H "Content-Type: application/json" \
  -d '{"text": "Hello world", "from_lang": "en", "to_lang": "es"}'
```

### Test Event Streaming
```bash
# Run the example client
pip install python-socketio requests
python examples/client_example.py my-meeting-room
```

## 🔌 Integrations

### Webhook Example

Register a webhook to receive events:
```bash
curl -X POST http://localhost:9100/webhook/my-meeting \
  -H "Content-Type: application/json" \
  -d '{"url": "https://your-server.com/webhook"}'
```

### LLM Note Generation

Fetch a ready-to-use prompt:
```bash
curl http://localhost:9100/notes/my-meeting/prompt
```

## 📄 License

Open source - see LICENSE file.

## 🤝 Contributing

Contributions welcome! Please read CONTRIBUTING.md first.
