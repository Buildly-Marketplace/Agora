"""
Agora AI Note-Taker Example

This example demonstrates how to build an AI note-taker that:
1. Subscribes to meeting transcription events
2. Collects the transcript in real-time
3. Generates meeting notes when the meeting ends

This example uses a simple rule-based approach for demonstration.
In production, you would integrate with an LLM API.
"""

import sys
import json
import re
from datetime import datetime
from collections import defaultdict

import requests
import socketio

# Configuration
AI_GATEWAY_URL = "http://localhost:9100"

# Create Socket.IO client
sio = socketio.Client()


class MeetingNoteTaker:
    """
    Collects meeting events and generates notes.
    """
    
    def __init__(self, meeting_id: str):
        self.meeting_id = meeting_id
        self.started_at = datetime.utcnow()
        
        # Collect transcript segments
        self.segments = []
        
        # Track participants
        self.participants = {}
        
        # Track languages detected
        self.languages = set()
        
        # Track potential action items (simple regex patterns)
        self.action_patterns = [
            r"(?:I will|I'll|we will|we'll|let's|should|need to|have to|must)\s+(.+)",
            r"(?:action item|todo|task)[:.]?\s*(.+)",
            r"(?:please|can you|could you)\s+(.+)",
        ]
        self.action_items = []
        
        # Track questions (sentences ending with ?)
        self.questions = []
        
        # Track decisions (keywords)
        self.decision_patterns = [
            r"(?:decided|agreed|conclusion|final decision)[:.]?\s*(.+)",
            r"(?:we're going with|let's go with)\s+(.+)",
        ]
        self.decisions = []
    
    def add_segment(self, segment: dict):
        """Add a transcription segment and analyze it."""
        self.segments.append(segment)
        
        text = segment.get("text", "")
        speaker = segment.get("speaker_name", "Unknown")
        language = segment.get("language", "en")
        
        self.languages.add(language)
        
        # Check for questions
        if "?" in text:
            sentences = text.split(".")
            for sentence in sentences:
                if "?" in sentence:
                    self.questions.append({
                        "speaker": speaker,
                        "question": sentence.strip()
                    })
        
        # Check for action items
        text_lower = text.lower()
        for pattern in self.action_patterns:
            matches = re.findall(pattern, text_lower, re.IGNORECASE)
            for match in matches:
                self.action_items.append({
                    "speaker": speaker,
                    "item": match.strip()
                })
        
        # Check for decisions
        for pattern in self.decision_patterns:
            matches = re.findall(pattern, text_lower, re.IGNORECASE)
            for match in matches:
                self.decisions.append({
                    "speaker": speaker,
                    "decision": match.strip()
                })
    
    def add_participant(self, participant: dict):
        """Track participant joining."""
        pid = participant.get("id", "unknown")
        self.participants[pid] = participant
    
    def remove_participant(self, participant: dict):
        """Track participant leaving."""
        pid = participant.get("id", "unknown")
        if pid in self.participants:
            self.participants[pid]["left_at"] = datetime.utcnow().isoformat()
    
    def generate_summary(self) -> str:
        """Generate a summary of the discussion."""
        if not self.segments:
            return "No discussion captured."
        
        # Simple extractive summary: first and last few segments
        summary_segments = []
        
        # Introduction (first 3 segments)
        for seg in self.segments[:3]:
            summary_segments.append(seg.get("text", ""))
        
        # Key middle segments (longest segments, likely most substantive)
        middle_segments = sorted(
            self.segments[3:-3] if len(self.segments) > 6 else [],
            key=lambda s: len(s.get("text", "")),
            reverse=True
        )[:3]
        for seg in middle_segments:
            summary_segments.append(seg.get("text", ""))
        
        # Conclusion (last 2 segments)
        for seg in self.segments[-2:]:
            summary_segments.append(seg.get("text", ""))
        
        return " ".join(summary_segments)
    
    def generate_notes(self) -> str:
        """Generate formatted meeting notes."""
        ended_at = datetime.utcnow()
        duration = ended_at - self.started_at
        
        notes = []
        notes.append("=" * 60)
        notes.append("MEETING NOTES")
        notes.append("=" * 60)
        notes.append("")
        
        # Metadata
        notes.append(f"Meeting ID: {self.meeting_id}")
        notes.append(f"Date: {self.started_at.strftime('%Y-%m-%d %H:%M')} UTC")
        notes.append(f"Duration: {duration}")
        notes.append(f"Languages: {', '.join(self.languages)}")
        notes.append("")
        
        # Participants
        notes.append("## PARTICIPANTS")
        notes.append("-" * 40)
        for pid, p in self.participants.items():
            name = p.get("name", "Unknown")
            lang = p.get("language", "en")
            notes.append(f"• {name} ({lang})")
        notes.append("")
        
        # Summary
        notes.append("## SUMMARY")
        notes.append("-" * 40)
        notes.append(self.generate_summary())
        notes.append("")
        
        # Action Items
        if self.action_items:
            notes.append("## ACTION ITEMS")
            notes.append("-" * 40)
            seen = set()
            for item in self.action_items:
                text = item["item"]
                if text not in seen:
                    notes.append(f"• [{item['speaker']}] {text}")
                    seen.add(text)
            notes.append("")
        
        # Decisions
        if self.decisions:
            notes.append("## DECISIONS")
            notes.append("-" * 40)
            seen = set()
            for decision in self.decisions:
                text = decision["decision"]
                if text not in seen:
                    notes.append(f"• {text}")
                    seen.add(text)
            notes.append("")
        
        # Open Questions
        if self.questions:
            notes.append("## OPEN QUESTIONS")
            notes.append("-" * 40)
            seen = set()
            for q in self.questions[-10:]:  # Last 10 questions
                text = q["question"]
                if text not in seen and len(text) > 10:
                    notes.append(f"• [{q['speaker']}] {text}")
                    seen.add(text)
            notes.append("")
        
        # Statistics
        notes.append("## STATISTICS")
        notes.append("-" * 40)
        notes.append(f"Total segments: {len(self.segments)}")
        
        # Word count per speaker
        speaker_words = defaultdict(int)
        for seg in self.segments:
            speaker = seg.get("speaker_name", "Unknown")
            words = len(seg.get("text", "").split())
            speaker_words[speaker] += words
        
        notes.append("Words per speaker:")
        for speaker, words in sorted(speaker_words.items(), key=lambda x: x[1], reverse=True):
            notes.append(f"  • {speaker}: {words} words")
        
        notes.append("")
        notes.append("=" * 60)
        
        return "\n".join(notes)


# Global note-taker instance
note_taker = None


# -----------------------------
# WEBSOCKET EVENT HANDLERS
# -----------------------------

@sio.event
def connect():
    print("✓ Connected to AI Gateway")

@sio.event
def disconnect():
    print("✗ Disconnected")

@sio.event
def subscribed(data):
    print(f"✓ Subscribed to meeting: {data.get('meeting_id')}")
    print("\nListening for meeting events...")
    print("-" * 40)

@sio.event
def meeting_event(data):
    global note_taker
    
    event_type = data.get("event_type", "")
    payload = data.get("payload", {})
    
    if event_type == "transcription.segment":
        # Add to note-taker
        note_taker.add_segment(payload)
        
        # Show live transcript
        speaker = payload.get("speaker_name", "Unknown")
        text = payload.get("text", "")
        print(f"[{speaker}]: {text[:80]}{'...' if len(text) > 80 else ''}")
        
    elif event_type == "participant.joined":
        participant = payload.get("participant", {})
        note_taker.add_participant(participant)
        print(f"→ {participant.get('name')} joined")
        
    elif event_type == "participant.left":
        participant = payload.get("participant", {})
        note_taker.remove_participant(participant)
        print(f"← {participant.get('name')} left")
        
    elif event_type == "meeting.ended":
        print("\n" + "=" * 60)
        print("MEETING ENDED - Generating notes...")
        print("=" * 60)
        print(note_taker.generate_notes())


def main():
    global note_taker
    
    if len(sys.argv) < 2:
        print("Usage: python note_taker_example.py <meeting_id>")
        sys.exit(1)
    
    meeting_id = sys.argv[1]
    note_taker = MeetingNoteTaker(meeting_id)
    
    print(f"""
╔══════════════════════════════════════════════════════════════╗
║  AGORA AI Note-Taker                                          ║
║  Meeting: {meeting_id:<49}  ║
╚══════════════════════════════════════════════════════════════╝
""")
    
    try:
        sio.connect(AI_GATEWAY_URL)
        sio.emit("subscribe", {"meeting_id": meeting_id, "replay": True})
        sio.wait()
        
    except KeyboardInterrupt:
        print("\n\nGenerating notes from captured content...")
        print(note_taker.generate_notes())
        sio.disconnect()
        
    except Exception as e:
        print(f"Error: {e}")
        sys.exit(1)


if __name__ == "__main__":
    main()
