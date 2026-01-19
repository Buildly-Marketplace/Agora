import { useEffect, useState, useRef, useCallback } from 'react'
import { useRouter } from 'next/router'
import { useAuth } from '../_app'
import { io, Socket } from 'socket.io-client'

interface Transcript {
  id: string
  speaker: string
  text: string
  translation?: string
  timestamp: Date
  language: string
}

const LANGUAGES = [
  { code: 'en', name: 'English' },
  { code: 'es', name: 'Spanish' },
  { code: 'fr', name: 'French' },
  { code: 'de', name: 'German' },
  { code: 'zh', name: 'Chinese' },
  { code: 'ja', name: 'Japanese' },
  { code: 'ko', name: 'Korean' },
  { code: 'pt', name: 'Portuguese' },
  { code: 'ru', name: 'Russian' },
  { code: 'ar', name: 'Arabic' },
  { code: 'it', name: 'Italian' },
  { code: 'hi', name: 'Hindi' },
]

export default function MeetingRoom() {
  const router = useRouter()
  const { room } = router.query
  const { user, organization } = useAuth()
  
  const [transcripts, setTranscripts] = useState<Transcript[]>([])
  const [targetLanguage, setTargetLanguage] = useState('es')
  const [showTranscription, setShowTranscription] = useState(true)
  const [isRecording, setIsRecording] = useState(false)
  const [jitsiLoaded, setJitsiLoaded] = useState(false)
  const [connectionStatus, setConnectionStatus] = useState<'disconnected' | 'connecting' | 'connected'>('disconnected')
  
  const jitsiContainerRef = useRef<HTMLDivElement>(null)
  const jitsiApiRef = useRef<any>(null)
  const transcriptEndRef = useRef<HTMLDivElement>(null)
  const socketRef = useRef<Socket | null>(null)
  const mediaRecorderRef = useRef<MediaRecorder | null>(null)
  const audioContextRef = useRef<AudioContext | null>(null)

  // Scroll to bottom of transcripts
  useEffect(() => {
    transcriptEndRef.current?.scrollIntoView({ behavior: 'smooth' })
  }, [transcripts])

  // Initialize Jitsi Meet
  useEffect(() => {
    if (!room || typeof window === 'undefined') return

    const loadJitsiScript = () => {
      return new Promise<void>((resolve, reject) => {
        if ((window as any).JitsiMeetExternalAPI) {
          resolve()
          return
        }

        const script = document.createElement('script')
        script.src = 'http://localhost:8443/external_api.js'
        script.async = true
        script.onload = () => resolve()
        script.onerror = () => reject(new Error('Failed to load Jitsi API'))
        document.head.appendChild(script)
      })
    }

    const initJitsi = async () => {
      try {
        await loadJitsiScript()

        if (!jitsiContainerRef.current) return

        const displayName = user?.email?.split('@')[0] || 'Guest'
        const brandName = organization?.brand_name || 'Buildly'

        const options = {
          roomName: `${brandName.toLowerCase().replace(/\s+/g, '-')}-${room}`,
          parentNode: jitsiContainerRef.current,
          width: '100%',
          height: '100%',
          configOverwrite: {
            startWithAudioMuted: false,
            startWithVideoMuted: false,
            disableDeepLinking: true,
            prejoinPageEnabled: false,
            toolbarButtons: [
              'microphone', 'camera', 'closedcaptions', 'desktop', 'fullscreen',
              'fodeviceselection', 'hangup', 'chat', 'raisehand',
              'videoquality', 'filmstrip', 'invite', 'feedback', 'stats',
              'shortcuts', 'tileview', 'select-background', 'download', 'help',
              'mute-everyone', 'mute-video-everyone', 'security'
            ],
          },
          interfaceConfigOverwrite: {
            SHOW_JITSI_WATERMARK: false,
            SHOW_WATERMARK_FOR_GUESTS: false,
            DEFAULT_REMOTE_DISPLAY_NAME: 'Guest',
            TOOLBAR_ALWAYS_VISIBLE: true,
            MOBILE_APP_PROMO: false,
            APP_NAME: brandName,
            NATIVE_APP_NAME: brandName,
          },
          userInfo: {
            displayName: displayName,
            email: user?.email || '',
          }
        }

        jitsiApiRef.current = new (window as any).JitsiMeetExternalAPI('localhost:8443', options)

        jitsiApiRef.current.addEventListener('videoConferenceJoined', () => {
          setJitsiLoaded(true)
          console.log('Joined meeting')
        })

        jitsiApiRef.current.addEventListener('videoConferenceLeft', () => {
          router.push('/admin/meetings')
        })

      } catch (error) {
        console.error('Failed to initialize Jitsi:', error)
      }
    }

    initJitsi()

    return () => {
      if (jitsiApiRef.current) {
        jitsiApiRef.current.dispose()
      }
    }
  }, [room, user, organization, router])

  // Initialize WebSocket connection to transcription service
  useEffect(() => {
    if (!room) return

    const socket = io('http://localhost:9000', {
      transports: ['websocket', 'polling'],
    })

    socket.on('connect', () => {
      console.log('Connected to transcription service')
      setConnectionStatus('connected')
      socket.emit('join_session', { session_id: room, target_language: targetLanguage })
    })

    socket.on('disconnect', () => {
      console.log('Disconnected from transcription service')
      setConnectionStatus('disconnected')
    })

    socket.on('transcription', (data: { text: string, translation?: string, language: string }) => {
      const newTranscript: Transcript = {
        id: Date.now().toString(),
        speaker: 'Participant',
        text: data.text,
        translation: data.translation,
        timestamp: new Date(),
        language: data.language
      }
      setTranscripts(prev => [...prev, newTranscript])
    })

    socket.on('error', (error: { message: string }) => {
      console.error('Transcription error:', error.message)
    })

    socketRef.current = socket

    return () => {
      socket.disconnect()
    }
  }, [room, targetLanguage])

  // Start/stop audio capture and transcription
  const toggleRecording = useCallback(async () => {
    if (isRecording) {
      // Stop recording
      if (mediaRecorderRef.current) {
        mediaRecorderRef.current.stop()
        mediaRecorderRef.current.stream.getTracks().forEach(track => track.stop())
        mediaRecorderRef.current = null
      }
      setIsRecording(false)
    } else {
      // Start recording
      try {
        const stream = await navigator.mediaDevices.getUserMedia({ audio: true })
        
        const mediaRecorder = new MediaRecorder(stream, {
          mimeType: 'audio/webm;codecs=opus'
        })

        mediaRecorder.ondataavailable = async (event) => {
          if (event.data.size > 0 && socketRef.current?.connected) {
            // Convert blob to base64 and send
            const reader = new FileReader()
            reader.onloadend = () => {
              const base64Audio = (reader.result as string).split(',')[1]
              socketRef.current?.emit('audio_data', { 
                audio: base64Audio,
                target_language: targetLanguage
              })
            }
            reader.readAsDataURL(event.data)
          }
        }

        mediaRecorder.start(3000) // Send chunks every 3 seconds
        mediaRecorderRef.current = mediaRecorder
        setIsRecording(true)

      } catch (error) {
        console.error('Failed to start recording:', error)
        alert('Failed to access microphone. Please allow microphone access.')
      }
    }
  }, [isRecording, targetLanguage])

  const handleLanguageChange = (newLanguage: string) => {
    setTargetLanguage(newLanguage)
    if (socketRef.current?.connected) {
      socketRef.current.emit('set_target_language', { target_language: newLanguage })
    }
  }

  const leaveMeeting = () => {
    if (jitsiApiRef.current) {
      jitsiApiRef.current.executeCommand('hangup')
    }
    router.push('/admin/meetings')
  }

  return (
    <div className="h-screen flex bg-slate-900">
      {/* Main Video Area */}
      <div className={`flex-1 flex flex-col ${showTranscription ? 'mr-96' : ''} transition-all duration-300`}>
        {/* Meeting Header */}
        <div className="h-14 bg-slate-800/50 backdrop-blur border-b border-slate-700 flex items-center justify-between px-4">
          <div className="flex items-center space-x-3">
            <div 
              className="w-8 h-8 rounded-lg flex items-center justify-center text-white font-bold text-sm"
              style={{ 
                backgroundColor: organization?.primary_color || '#6366f1'
              }}
            >
              {organization?.brand_name?.[0] || 'B'}
            </div>
            <div>
              <h1 className="text-white font-medium">{organization?.brand_name || 'Buildly'} Meeting</h1>
              <p className="text-slate-400 text-xs">Room: {room}</p>
            </div>
          </div>
          
          <div className="flex items-center space-x-3">
            {/* Connection Status */}
            <div className={`flex items-center space-x-2 px-3 py-1.5 rounded-lg text-sm ${
              connectionStatus === 'connected' 
                ? 'bg-green-500/20 text-green-400' 
                : connectionStatus === 'connecting'
                ? 'bg-yellow-500/20 text-yellow-400'
                : 'bg-red-500/20 text-red-400'
            }`}>
              <div className={`w-2 h-2 rounded-full ${
                connectionStatus === 'connected' 
                  ? 'bg-green-400' 
                  : connectionStatus === 'connecting'
                  ? 'bg-yellow-400 animate-pulse'
                  : 'bg-red-400'
              }`}></div>
              <span className="capitalize">{connectionStatus}</span>
            </div>

            {/* Transcription Toggle */}
            <button
              onClick={() => setShowTranscription(!showTranscription)}
              className={`p-2 rounded-lg transition ${
                showTranscription 
                  ? 'bg-primary-500 text-white' 
                  : 'bg-slate-700 text-slate-300 hover:bg-slate-600'
              }`}
              title="Toggle Transcription Panel"
            >
              <svg className="w-5 h-5" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M7 8h10M7 12h4m1 8l-4-4H5a2 2 0 01-2-2V6a2 2 0 012-2h14a2 2 0 012 2v8a2 2 0 01-2 2h-3l-4 4z" />
              </svg>
            </button>

            {/* Leave Button */}
            <button
              onClick={leaveMeeting}
              className="bg-red-500 hover:bg-red-600 text-white px-4 py-2 rounded-lg transition flex items-center space-x-2"
            >
              <svg className="w-5 h-5" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M17 16l4-4m0 0l-4-4m4 4H7m6 4v1a3 3 0 01-3 3H6a3 3 0 01-3-3V7a3 3 0 013-3h4a3 3 0 013 3v1" />
              </svg>
              <span>Leave</span>
            </button>
          </div>
        </div>

        {/* Jitsi Container */}
        <div className="flex-1 relative">
          <div ref={jitsiContainerRef} className="absolute inset-0" />
          
          {!jitsiLoaded && (
            <div className="absolute inset-0 flex items-center justify-center bg-slate-900">
              <div className="text-center">
                <div className="animate-spin rounded-full h-12 w-12 border-t-2 border-b-2 border-primary-500 mx-auto mb-4"></div>
                <p className="text-slate-400">Connecting to meeting...</p>
              </div>
            </div>
          )}
        </div>
      </div>

      {/* Transcription Panel */}
      {showTranscription && (
        <div className="fixed right-0 top-0 bottom-0 w-96 bg-slate-800 border-l border-slate-700 flex flex-col animate-slide-in">
          {/* Panel Header */}
          <div className="p-4 border-b border-slate-700">
            <div className="flex items-center justify-between mb-4">
              <h2 className="text-lg font-semibold text-white">Live Transcription</h2>
              <button
                onClick={() => setShowTranscription(false)}
                className="p-1 text-slate-400 hover:text-white transition"
              >
                <svg className="w-5 h-5" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                  <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M6 18L18 6M6 6l12 12" />
                </svg>
              </button>
            </div>

            {/* Language Selector */}
            <div className="flex items-center space-x-2">
              <label className="text-sm text-slate-400">Translate to:</label>
              <select
                value={targetLanguage}
                onChange={(e) => handleLanguageChange(e.target.value)}
                className="input py-1.5 text-sm flex-1"
              >
                {LANGUAGES.map(lang => (
                  <option key={lang.code} value={lang.code}>{lang.name}</option>
                ))}
              </select>
            </div>

            {/* Record Button */}
            <button
              onClick={toggleRecording}
              className={`mt-3 w-full py-2.5 rounded-lg font-medium transition flex items-center justify-center space-x-2 ${
                isRecording 
                  ? 'bg-red-500 hover:bg-red-600 text-white' 
                  : 'bg-primary-500 hover:bg-primary-600 text-white'
              }`}
            >
              {isRecording ? (
                <>
                  <div className="w-3 h-3 bg-white rounded-full animate-pulse"></div>
                  <span>Stop Transcription</span>
                </>
              ) : (
                <>
                  <svg className="w-5 h-5" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                    <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M19 11a7 7 0 01-7 7m0 0a7 7 0 01-7-7m7 7v4m0 0H8m4 0h4m-4-8a3 3 0 01-3-3V5a3 3 0 116 0v6a3 3 0 01-3 3z" />
                  </svg>
                  <span>Start Transcription</span>
                </>
              )}
            </button>
          </div>

          {/* Transcripts */}
          <div className="flex-1 overflow-y-auto p-4 space-y-4">
            {transcripts.length === 0 ? (
              <div className="text-center py-12">
                <svg className="w-12 h-12 mx-auto text-slate-600 mb-4" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                  <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M8 12h.01M12 12h.01M16 12h.01M21 12c0 4.418-4.03 8-9 8a9.863 9.863 0 01-4.255-.949L3 20l1.395-3.72C3.512 15.042 3 13.574 3 12c0-4.418 4.03-8 9-8s9 3.582 9 8z" />
                </svg>
                <p className="text-slate-500">No transcriptions yet</p>
                <p className="text-slate-600 text-sm mt-1">Click &quot;Start Transcription&quot; to begin</p>
              </div>
            ) : (
              transcripts.map(transcript => (
                <div key={transcript.id} className="bg-slate-700/50 rounded-lg p-3">
                  <div className="flex items-center justify-between mb-2">
                    <span className="text-sm font-medium text-slate-300">{transcript.speaker}</span>
                    <span className="text-xs text-slate-500">
                      {transcript.timestamp.toLocaleTimeString()}
                    </span>
                  </div>
                  <p className="text-white">{transcript.text}</p>
                  {transcript.translation && (
                    <div className="mt-2 pt-2 border-t border-slate-600">
                      <p className="text-sm text-primary-400">{transcript.translation}</p>
                    </div>
                  )}
                </div>
              ))
            )}
            <div ref={transcriptEndRef} />
          </div>

          {/* Panel Footer */}
          <div className="p-4 border-t border-slate-700 text-center">
            <p className="text-xs text-slate-500">
              Powered by Whisper AI • Translations by Argos
            </p>
          </div>
        </div>
      )}
    </div>
  )
}
