# Agora Frontend

This is the Next.js frontend for the Agora multilingual video conferencing platform.

## Features

- 🎥 **Embedded Jitsi Meetings** - Video calls with custom branding
- 🗣️ **Live Transcription** - Real-time speech-to-text using Whisper AI
- 🌍 **Instant Translation** - Translate to 18+ languages in real-time
- 📅 **Meeting Scheduler** - Schedule meetings with Google Calendar integration
- 🎨 **Custom Branding** - Customize colors, logo, and brand name
- 🔐 **Authentication** - User accounts with organization support

## Tech Stack

- **Framework**: Next.js 14 (Pages Router)
- **Styling**: Tailwind CSS 3.3
- **Language**: TypeScript
- **Auth**: Session-based authentication
- **Real-time**: Socket.io for transcription

## Getting Started

### Prerequisites

- Node.js 18+
- npm or yarn

### Installation

```bash
# Install dependencies
npm install

# Start development server
npm run dev
```

### Docker

The frontend can also be run in Docker:

```bash
# From project root
docker compose up frontend
```

## Project Structure

```
frontend/
├── components/           # Reusable React components
│   └── AdminLayout.tsx   # Admin dashboard layout
├── pages/
│   ├── _app.tsx         # App wrapper with AuthProvider
│   ├── _document.tsx    # HTML document setup
│   ├── index.tsx        # Landing page
│   ├── login.tsx        # Login page
│   ├── register.tsx     # Registration page
│   ├── join.tsx         # Join meeting by code
│   ├── meeting/
│   │   └── [room].tsx   # Meeting room with Jitsi + transcription
│   └── admin/
│       ├── index.tsx    # Admin dashboard
│       ├── meetings/    # Meeting management
│       ├── calendar.tsx # Google Calendar integration
│       ├── branding.tsx # Brand customization
│       └── settings.tsx # Account settings
├── styles/
│   └── globals.css      # Tailwind + custom styles
├── tailwind.config.js   # Tailwind configuration
├── next.config.js       # Next.js configuration
└── tsconfig.json        # TypeScript configuration
```

## Environment Variables

Create a `.env.local` file:

```env
NEXT_PUBLIC_JITSI_HOST=localhost:8443
NEXT_PUBLIC_API_URL=http://localhost:5000
NEXT_PUBLIC_TRANSCRIPTION_WS=ws://localhost:9000
```

## API Proxy

The frontend proxies API requests to the admin backend. See `next.config.js` for the proxy configuration.

## Branding

Organization branding is loaded from the admin API and applied via CSS custom properties:

- `--primary`: Primary brand color
- `--secondary`: Secondary brand color
- `--accent`: Accent color

## License

MIT
