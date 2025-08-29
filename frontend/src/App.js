// frontend/src/App.js - DocTalk AI React Frontend

import React, { useState, useRef, useEffect } from 'react';
import './App.css';

function App() {
  const [messages, setMessages] = useState([
    { 
      text: "Hello! I'm DocTalk AI. I can help you book, reschedule, or cancel GP appointments. Click the microphone to start speaking!", 
      isUser: false, 
      timestamp: new Date() 
    }
  ]);
  const [isRecording, setIsRecording] = useState(false);
  const [isConnected, setIsConnected] = useState(false);
  const [status, setStatus] = useState('Ready to connect');
  const [error, setError] = useState(null);
  
  const websocketRef = useRef(null);
  const mediaRecorderRef = useRef(null);
  const audioStreamRef = useRef(null);
  const messagesEndRef = useRef(null);

  // Auto scroll to bottom when messages change
  const scrollToBottom = () => {
    messagesEndRef.current?.scrollIntoView({ behavior: "smooth" });
  };

  useEffect(() => {
    scrollToBottom();
  }, [messages]);

  // Cleanup on component unmount
  useEffect(() => {
    return () => {
      stopRecording();
    };
  }, []);

  const addMessage = (text, isUser = false) => {
    const newMessage = {
      text,
      isUser,
      timestamp: new Date()
    };
    setMessages(prev => [...prev, newMessage]);
    setError(null); // Clear any previous errors
  };

  const updateStatus = (text, type = 'info') => {
    setStatus(text);
    console.log(`Status: ${text} (${type})`);
  };

  const handleError = (errorMessage) => {
    setError(errorMessage);
    updateStatus(`Error: ${errorMessage}`, 'error');
    console.error('App Error:', errorMessage);
  };

  const startRecording = async () => {
    try {
      setError(null);
      updateStatus('Requesting microphone access...', 'info');

      // Request microphone access with optimal settings
      const stream = await navigator.mediaDevices.getUserMedia({
        audio: {
          sampleRate: 16000,
          channelCount: 1,
          echoCancellation: true,
          noiseSuppression: true,
          autoGainControl: true
        }
      });

      audioStreamRef.current = stream;
      updateStatus('Connecting to server...', 'info');

      // Connect to WebSocket
      const wsProtocol = window.location.protocol === 'https:' ? 'wss:' : 'ws:';
      const wsUrl = `${wsProtocol}//${window.location.hostname}:8000/ws/voice`;
      
      websocketRef.current = new WebSocket(wsUrl);

      // WebSocket event handlers
      websocketRef.current.onopen = () => {
        setIsConnected(true);
        updateStatus('Connected - Listening...', 'success');
        console.log('WebSocket connected successfully');
      };

      websocketRef.current.onmessage = (event) => {
        try {
          const data = JSON.parse(event.data);
          
          if (data.type === 'transcript') {
            addMessage(data.text, true);
            console.log('Received transcript:', data.text);
          } else if (data.type === 'response') {
            addMessage(data.text, false);
            console.log('Received AI response:', data.text);
            
            // Play audio response if available
            if (data.audio) {
              try {
                const audio = new Audio(`data:audio/mpeg;base64,${data.audio}`);
                audio.volume = 0.8;
                audio.play().catch(audioError => {
                  console.warn('Audio playback failed:', audioError);
                });
              } catch (audioError) {
                console.warn('Audio processing failed:', audioError);
              }
            }
          }
        } catch (parseError) {
          console.error('Failed to parse WebSocket message:', parseError);
        }
      };

      websocketRef.current.onerror = (error) => {
        console.error('WebSocket error:', error);
        handleError('Connection failed. Please check your internet connection.');
        setIsConnected(false);
      };

      websocketRef.current.onclose = (event) => {
        console.log('WebSocket closed:', event.code, event.reason);
        setIsConnected(false);
        setIsRecording(false);
        
        if (event.code !== 1000) { // Not a normal closure
          updateStatus('Connection lost. Please try again.');
        } else {
          updateStatus('Disconnected');
        }
      };

      // Setup MediaRecorder for audio capture
      const mimeType = MediaRecorder.isTypeSupported('audio/webm;codecs=opus') 
        ? 'audio/webm;codecs=opus' 
        : MediaRecorder.isTypeSupported('audio/webm') 
        ? 'audio/webm' 
        : 'audio/wav';

      const mediaRecorder = new MediaRecorder(stream, {
        mimeType: mimeType
      });
      
      mediaRecorderRef.current = mediaRecorder;

      mediaRecorder.ondataavailable = (event) => {
        if (websocketRef.current && 
            websocketRef.current.readyState === WebSocket.OPEN && 
            event.data.size > 0) {
          websocketRef.current.send(event.data);
        }
      };

      mediaRecorder.onerror = (error) => {
        console.error('MediaRecorder error:', error);
        handleError('Microphone recording failed');
      };

      mediaRecorder.onstop = () => {
        console.log('MediaRecorder stopped');
      };

      // Start recording with chunks every 250ms
      mediaRecorder.start(250);
      setIsRecording(true);
      updateStatus('Recording...', 'recording');

    } catch (error) {
      console.error('Error starting recording:', error);
      
      if (error.name === 'NotAllowedError') {
        handleError('Microphone access denied. Please allow microphone permissions.');
      } else if (error.name === 'NotFoundError') {
        handleError('No microphone found. Please connect a microphone.');
      } else {
        handleError('Failed to start recording. Please try again.');
      }
    }
  };

  const stopRecording = () => {
    console.log('Stopping recording...');
    
    // Stop MediaRecorder
    if (mediaRecorderRef.current && mediaRecorderRef.current.state !== 'inactive') {
      mediaRecorderRef.current.stop();
    }
    
    // Stop audio tracks
    if (audioStreamRef.current) {
      audioStreamRef.current.getTracks().forEach(track => {
        track.stop();
        console.log('Audio track stopped');
      });
      audioStreamRef.current = null;
    }
    
    // Close WebSocket connection
    if (websocketRef.current && websocketRef.current.readyState === WebSocket.OPEN) {
      websocketRef.current.close(1000, 'User stopped recording');
    }

    setIsRecording(false);
    setIsConnected(false);
    updateStatus('Ready to connect');
  };

  const toggleRecording = () => {
    if (isRecording) {
      stopRecording();
    } else {
      startRecording();
    }
  };

  const clearChat = () => {
    setMessages([
      { 
        text: "Hello! I'm DocTalk AI. I can help you book, reschedule, or cancel GP appointments. Click the microphone to start speaking!", 
        isUser: false, 
        timestamp: new Date() 
      }
    ]);
    setError(null);
  };

  const downloadTranscript = () => {
    if (messages.length <= 1) {
      alert('No conversation to download.');
      return;
    }

    let transcript = 'DocTalk AI Conversation Transcript\n';
    transcript += '=====================================\n\n';
    
    messages.forEach((message, index) => {
      if (index === 0) return; // Skip initial greeting
      
      const role = message.isUser ? 'Patient' : 'DocTalk AI';
      const time = message.timestamp.toLocaleString();
      transcript += `[${time}] ${role}: ${message.text}\n\n`;
    });
    
    const blob = new Blob([transcript], { type: 'text/plain' });
    const url = window.URL.createObjectURL(blob);
    const a = document.createElement('a');
    a.href = url;
    a.download = `doctalk_conversation_${new Date().toISOString().split('T')[0]}.txt`;
    document.body.appendChild(a);
    a.click();
    document.body.removeChild(a);
    window.URL.revokeObjectURL(url);
  };

  // Handle keyboard shortcuts
  useEffect(() => {
    const handleKeyPress = (event) => {
      if (event.code === 'Space' && event.target === document.body) {
        event.preventDefault();
        toggleRecording();
      } else if (event.code === 'Escape' && isRecording) {
        stopRecording();
      }
    };

    document.addEventListener('keydown', handleKeyPress);
    return () => {
      document.removeEventListener('keydown', handleKeyPress);
    };
  }, [isRecording]);

  return (
    <div className="app">
      <div className="container">
        <header className="header">
          <h1>🩺 DocTalk AI</h1>
          <p>Real-Time GP Booking Voice Assistant</p>
          <div className="status-badge">
            <div className="status-dot"></div>
            <span>Powered by Gemini AI</span>
          </div>
        </header>

        <div className="chat-container">
          <div className="messages">
            {messages.map((message, index) => (
              <div
                key={index}
                className={`message ${message.isUser ? 'user-message' : 'ai-message'}`}
              >
                <div className="message-content">
                  {message.text}
                </div>
                <div className="message-time">
                  {message.timestamp.toLocaleTimeString()}
                </div>
              </div>
            ))}
            <div ref={messagesEndRef} />
          </div>
        </div>

        {error && (
          <div className="error-banner">
            <span className="error-icon">⚠️</span>
            <span className="error-text">{error}</span>
            <button 
              className="error-close" 
              onClick={() => setError(null)}
              aria-label="Close error"
            >
              ×
            </button>
          </div>
        )}

        <div className="controls">
          <button
            className={`mic-button ${isRecording ? 'recording' : ''} ${isConnected ? 'connected' : ''}`}
            onClick={toggleRecording}
            disabled={isConnected && !isRecording ? false : false}
            aria-label={isRecording ? 'Stop recording' : 'Start recording'}
          >
            {isRecording ? '⏹️' : '🎤'}
          </button>
          
          <div className="control-buttons">
            <button 
              className="control-button clear-button" 
              onClick={clearChat}
              aria-label="Clear conversation"
            >
              🗑️ Clear
            </button>
            <button 
              className="control-button download-button" 
              onClick={downloadTranscript}
              disabled={messages.length <= 1}
              aria-label="Download transcript"
            >
              📄 Download
            </button>
          </div>
        </div>

        <div className={`status-panel ${isConnected ? 'connected' : isRecording ? 'recording' : 'disconnected'}`}>
          <div className="status-indicator"></div>
          <span className="status-text">{status}</span>
        </div>

        <div className="info-panel">
          <h3>💡 How to Use DocTalk AI</h3>
          
          <div className="info-grid">
            <div className="info-card">
              <h4>🎯 Getting Started</h4>
              <ul>
                <li>Click the red microphone button to start</li>
                <li>Wait for "Connected - Listening..." status</li>
                <li>Speak clearly into your microphone</li>
                <li>Listen to DocTalk AI's responses</li>
              </ul>
            </div>
            
            <div className="info-card">
              <h4>📅 Booking Examples</h4>
              <ul>
                <li>"I want to see Dr. Smith tomorrow at 10 AM"</li>
                <li>"Book me an appointment with Dr. Johnson"</li>
                <li>"Schedule me for next Friday morning"</li>
                <li>"I need to see a doctor this week"</li>
              </ul>
            </div>
            
            <div className="info-card">
              <h4>🔄 Other Actions</h4>
              <ul>
                <li>"Cancel my appointment with Dr. Brown"</li>
                <li>"Reschedule my Tuesday appointment"</li>
                <li>"Do I have any appointments this week?"</li>
                <li>"What doctors are available?"</li>
              </ul>
            </div>
            
            <div className="info-card">
              <h4>⌨️ Keyboard Shortcuts</h4>
              <ul>
                <li><strong>Spacebar:</strong> Toggle recording on/off</li>
                <li><strong>Escape:</strong> Stop recording immediately</li>
                <li><strong>Clear button:</strong> Reset conversation</li>
                <li><strong>Download:</strong> Save conversation transcript</li>
              </ul>
            </div>
          </div>

          <div className="tech-info">
            <h4>🔧 Technical Details</h4>
            <p>
              Powered by <strong>Deepgram Nova-2</strong> for speech recognition, 
              <strong> Google Gemini</strong> for intelligent conversation, and 
              <strong> ElevenLabs</strong> for natural voice synthesis.
            </p>
          </div>
        </div>
      </div>
    </div>
  );
}

export default App;