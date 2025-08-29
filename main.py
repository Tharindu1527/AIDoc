# main.py - DocTalk AI Main Application

# DocTalk AI - Real-Time GP Booking Voice Agent
# Complete Implementation with Gemini

from pydantic import BaseModel, Field
from typing import Optional, List
from datetime import datetime, date, time, timedelta
from enum import Enum
import pymongo
from motor.motor_asyncio import AsyncIOMotorClient
import os
from dotenv import load_dotenv
import asyncio
import json
import websockets
from deepgram import Deepgram
import google.generativeai as genai
import aiohttp
from elevenlabs import generate, Voice, VoiceSettings
from fastapi import FastAPI, WebSocket, WebSocketDisconnect, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse, HTMLResponse
import base64
import uvicorn
import contextlib
from aiohttp import ClientConnectionError

load_dotenv()

# ================================
# 1. DATABASE MODELS AND ENUMS
# ================================

class AppointmentStatus(str, Enum):
    SCHEDULED = "scheduled"
    CANCELLED = "cancelled"
    COMPLETED = "completed"
    RESCHEDULED = "rescheduled"

class Intent(str, Enum):
    BOOK = "book"
    RESCHEDULE = "reschedule"
    CANCEL = "cancel"
    QUERY = "query"
    GREETING = "greeting"
    UNCLEAR = "unclear"

class Appointment(BaseModel):
    id: Optional[str] = Field(alias="_id")
    patient_id: str
    patient_name: str
    doctor: str
    date: date
    time: time
    status: AppointmentStatus = AppointmentStatus.SCHEDULED
    created_at: datetime = Field(default_factory=datetime.utcnow)
    updated_at: datetime = Field(default_factory=datetime.utcnow)

class AppointmentRequest(BaseModel):
    patient_name: str
    doctor: str
    date: str  # YYYY-MM-DD format
    time: str  # HH:MM format

class IntentResponse(BaseModel):
    intent: Intent
    entities: dict
    confidence: float
    response_text: str

# ================================
# 2. DATABASE MANAGER
# ================================

class DatabaseManager:
    def __init__(self):
        self.client = None
        self.db = None
        self.appointments_collection = None
    
    async def connect(self):
        mongodb_url = os.getenv("MONGODB_URL", "mongodb://localhost:27017")
        self.client = AsyncIOMotorClient(mongodb_url)
        self.db = self.client.doctalk_ai
        self.appointments_collection = self.db.appointments
        
        # Create indexes
        await self.appointments_collection.create_index([("patient_id", 1), ("date", 1), ("time", 1)])
        await self.appointments_collection.create_index([("doctor", 1), ("date", 1)])
    
    async def create_appointment(self, appointment_data: dict) -> str:
        result = await self.appointments_collection.insert_one(appointment_data)
        return str(result.inserted_id)
    
    async def get_appointments(self, patient_id: str = None, doctor: str = None, date: date = None):
        query = {}
        if patient_id:
            query["patient_id"] = patient_id
        if doctor:
            query["doctor"] = doctor
        if date:
            query["date"] = date
        
        cursor = self.appointments_collection.find(query)
        appointments = []
        async for appointment in cursor:
            appointment["_id"] = str(appointment["_id"])
            appointments.append(appointment)
        return appointments
    
    async def update_appointment(self, appointment_id: str, update_data: dict):
        update_data["updated_at"] = datetime.utcnow()
        result = await self.appointments_collection.update_one(
            {"_id": appointment_id}, 
            {"$set": update_data}
        )
        return result.modified_count > 0
    
    async def delete_appointment(self, appointment_id: str):
        result = await self.appointments_collection.delete_one({"_id": appointment_id})
        return result.deleted_count > 0
    
    async def check_availability(self, doctor: str, appointment_date: date, appointment_time: time) -> bool:
        existing = await self.appointments_collection.find_one({
            "doctor": doctor,
            "date": appointment_date,
            "time": appointment_time,
            "status": {"$ne": AppointmentStatus.CANCELLED}
        })
        return existing is None

# ================================
# 3. DEEPGRAM STT INTEGRATION
# ================================

class DeepgramSTT:
    def __init__(self, api_key: str):
        self.api_key = api_key
        self.deepgram = Deepgram(api_key)
    
    async def start_streaming(self, websocket, on_transcript):
        try:
            # Use aiohttp WebSocket client to set headers reliably
            async with aiohttp.ClientSession() as session:
                url = (
                    "wss://api.deepgram.com/v1/listen?"
                    "model=nova-2&encoding=opus&sample_rate=48000&channels=1"
                )
                async with session.ws_connect(
                    url,
                    headers={"Authorization": f"Token {self.api_key}"}
                ) as deepgram_ws:

                    async def handle_deepgram_response():
                        async for msg in deepgram_ws:
                            if msg.type == aiohttp.WSMsgType.TEXT:
                                try:
                                    data = json.loads(msg.data)
                                    if data.get("is_final"):
                                        transcript = (
                                            data.get("channel", {})
                                            .get("alternatives", [{}])[0]
                                            .get("transcript", "")
                                        )
                                        if transcript.strip():
                                            await on_transcript(transcript)
                                except Exception as parse_error:
                                    print(f"Deepgram response parse error: {parse_error}")
                            elif msg.type in (aiohttp.WSMsgType.CLOSE, aiohttp.WSMsgType.CLOSING, aiohttp.WSMsgType.CLOSED):
                                # Deepgram is closing; exit listener
                                break
                            elif msg.type == aiohttp.WSMsgType.ERROR:
                                print(f"Deepgram WS error: {deepgram_ws.exception()}")
                                break

                    # Start handling responses
                    response_task = asyncio.create_task(handle_deepgram_response())

                    # Forward audio from client (FastAPI WebSocket) to Deepgram
                    try:
                        while True:
                            message = await websocket.receive()
                            if not message:
                                break

                            data_bytes = message.get("bytes")
                            data_text = message.get("text")

                            if data_text is not None:
                                if data_text == "stop":
                                    break
                                # ignore any other control texts
                                continue

                            if data_bytes:
                                if deepgram_ws.closed:
                                    # Deepgram closed; stop forwarding
                                    break
                                try:
                                    await deepgram_ws.send_bytes(data_bytes)
                                except (aiohttp.ClientConnectionError, ConnectionResetError, RuntimeError) as send_error:
                                    print(f"Deepgram send error: {send_error}")
                                    break
                    except WebSocketDisconnect:
                        # Client closed the connection gracefully
                        pass
                    except RuntimeError as recv_error:
                        # FastAPI raises this after a disconnect message
                        if "disconnect message" not in str(recv_error).lower():
                            print(f"Client WS receive error: {recv_error}")
                    except Exception as recv_error:
                        print(f"Client WS receive error: {recv_error}")
                    finally:
                        # Close downstream Deepgram WS if still open
                        if not deepgram_ws.closed:
                            await deepgram_ws.close()
                        # Cancel response task if running
                        if not response_task.done():
                            response_task.cancel()
                            with contextlib.suppress(asyncio.CancelledError):
                                await response_task

        except Exception as e:
            print(f"Deepgram STT error: {e}")

# ================================
# 4. GEMINI INTENT PROCESSING
# ================================

class IntentProcessor:
    def __init__(self, api_key: str):
        genai.configure(api_key=api_key)
        self.model = genai.GenerativeModel('gemini-pro')
    
    async def process_intent(self, transcript: str, conversation_context: list = None) -> IntentResponse:
        try:
            system_prompt = """
            You are DocTalk AI, a GP booking assistant. Analyze the user's message and determine their intent.
            
            Available intents:
            - book: User wants to book a new appointment
            - reschedule: User wants to change an existing appointment
            - cancel: User wants to cancel an appointment
            - query: User wants to check/ask about appointments
            - greeting: User is greeting or starting conversation
            - unclear: Intent is not clear
            
            Extract relevant entities:
            - doctor_name: Name of the doctor
            - date: Preferred date (convert relative dates like "tomorrow" to actual dates)
            - time: Preferred time
            - patient_name: Patient's name
            
            Respond in JSON format:
            {
                "intent": "book/reschedule/cancel/query/greeting/unclear",
                "entities": {
                    "doctor_name": "extracted doctor name or null",
                    "date": "YYYY-MM-DD or null",
                    "time": "HH:MM or null",
                    "patient_name": "extracted name or null"
                },
                "confidence": 0.0-1.0,
                "response_text": "Natural response to the user"
            }
            
            Today's date is {today}. Tomorrow is {tomorrow}.
            
            User message: {transcript}
            """.format(
                today=datetime.now().strftime("%Y-%m-%d"),
                tomorrow=(datetime.now() + timedelta(days=1)).strftime("%Y-%m-%d"),
                transcript=transcript
            )
            
            # Add conversation context if available
            if conversation_context:
                context_text = "\n\nConversation context:\n"
                for msg in conversation_context[-10:]:  # Keep last 10 messages
                    role = "User" if msg["role"] == "user" else "Assistant"
                    context_text += f"{role}: {msg['content']}\n"
                system_prompt += context_text
            
            # Generate response using Gemini
            response = self.model.generate_content(system_prompt)
            
            # Parse JSON response
            response_text = response.text.strip()
            
            # Clean up the response if it has markdown formatting
            if response_text.startswith("```json"):
                response_text = response_text.replace("```json", "").replace("```", "").strip()
            elif response_text.startswith("```"):
                response_text = response_text.replace("```", "").strip()
            
            try:
                result = json.loads(response_text)
            except json.JSONDecodeError:
                # Fallback parsing if JSON is malformed
                print(f"Failed to parse JSON: {response_text}")
                result = {
                    "intent": "unclear",
                    "entities": {},
                    "confidence": 0.0,
                    "response_text": "I'm sorry, I didn't understand that. Could you please repeat?"
                }
            
            return IntentResponse(
                intent=Intent(result.get("intent", "unclear")),
                entities=result.get("entities", {}),
                confidence=result.get("confidence", 0.5),
                response_text=result.get("response_text", "I'm not sure how to help with that.")
            )
            
        except Exception as e:
            print(f"Intent processing error: {e}")
            return IntentResponse(
                intent=Intent.UNCLEAR,
                entities={},
                confidence=0.0,
                response_text="I'm sorry, I'm having trouble processing your request. Could you please try again?"
            )

# ================================
# 5. ELEVENLABS TTS INTEGRATION
# ================================

class ElevenLabsTTS:
    def __init__(self, api_key: str, voice_id: str = "21m00Tcm4TlvDq8ikWAM"):  # Default Rachel voice
        self.api_key = api_key
        self.voice_id = voice_id
        self.base_url = "https://api.elevenlabs.io/v1"
    
    async def generate_speech(self, text: str) -> bytes:
        try:
            # Use the synchronous generate function in an async context
            audio = generate(
                text=text,
                voice=Voice(
                    voice_id=self.voice_id,
                    settings=VoiceSettings(
                        stability=0.75,
                        similarity_boost=0.75,
                        style=0.0,
                        use_speaker_boost=True
                    )
                ),
                model="eleven_flash_v2"
            )
            return audio
        except Exception as e:
            print(f"TTS generation error: {e}")
            return b""
    
    async def generate_speech_streaming(self, text: str):
        """Streaming TTS for real-time audio generation"""
        try:
            headers = {
                "Accept": "audio/mpeg",
                "Content-Type": "application/json",
                "xi-api-key": self.api_key
            }
            
            data = {
                "text": text,
                "model_id": "eleven_flash_v2",
                "voice_settings": {
                    "stability": 0.75,
                    "similarity_boost": 0.75,
                    "style": 0.0,
                    "use_speaker_boost": True
                }
            }
            
            async with aiohttp.ClientSession() as session:
                url = f"{self.base_url}/text-to-speech/{self.voice_id}/stream"
                async with session.post(url, json=data, headers=headers) as response:
                    if response.status == 200:
                        async for chunk in response.content.iter_chunked(1024):
                            yield chunk
                    else:
                        print(f"TTS streaming error: {response.status}")
        except Exception as e:
            print(f"TTS streaming error: {e}")

# ================================
# 6. MAIN VOICE AGENT
# ================================

class VoiceAgent:
    def __init__(self, db_manager: DatabaseManager, intent_processor: IntentProcessor, tts: ElevenLabsTTS):
        self.db = db_manager
        self.intent_processor = intent_processor
        self.tts = tts
        self.conversation_context = []
        self.current_booking = {}
        
    async def process_message(self, transcript: str) -> tuple[str, bytes]:
        # Process intent
        intent_response = await self.intent_processor.process_intent(
            transcript, self.conversation_context
        )
        
        # Update conversation context
        self.conversation_context.append({"role": "user", "content": transcript})
        
        # Handle different intents
        response_text = await self._handle_intent(intent_response)
        
        # Generate audio response
        audio_response = await self.tts.generate_speech(response_text)
        
        # Update conversation context
        self.conversation_context.append({"role": "assistant", "content": response_text})
        
        return response_text, audio_response
    
    async def _handle_intent(self, intent_response: IntentResponse) -> str:
        intent = intent_response.intent
        entities = intent_response.entities
        
        if intent == Intent.GREETING:
            return "Hello! I'm DocTalk AI. I can help you book, reschedule, or cancel GP appointments. How can I assist you today?"
        
        elif intent == Intent.BOOK:
            return await self._handle_booking(entities)
        
        elif intent == Intent.RESCHEDULE:
            return await self._handle_reschedule(entities)
        
        elif intent == Intent.CANCEL:
            return await self._handle_cancellation(entities)
        
        elif intent == Intent.QUERY:
            return await self._handle_query(entities)
        
        else:
            return intent_response.response_text
    
    async def _handle_booking(self, entities: dict) -> str:
        doctor = entities.get("doctor_name")
        date_str = entities.get("date")
        time_str = entities.get("time")
        patient_name = entities.get("patient_name")
        
        # Store partial booking info
        if doctor:
            self.current_booking["doctor"] = doctor
        if date_str:
            self.current_booking["date"] = date_str
        if time_str:
            self.current_booking["time"] = time_str
        if patient_name:
            self.current_booking["patient_name"] = patient_name
        
        # Check if we have all required information
        required_fields = ["doctor", "date", "time", "patient_name"]
        missing_fields = [field for field in required_fields if field not in self.current_booking]
        
        if missing_fields:
            if "patient_name" in missing_fields:
                return "What's your name?"
            elif "doctor" in missing_fields:
                return "Which doctor would you like to see? We have Dr. Smith, Dr. Johnson, and Dr. Brown available."
            elif "date" in missing_fields:
                return "What date would you prefer for your appointment?"
            elif "time" in missing_fields:
                return "What time works best for you?"
        
        # Try to book the appointment
        try:
            from datetime import datetime, timedelta
            appointment_date = datetime.strptime(self.current_booking["date"], "%Y-%m-%d").date()
            appointment_time = datetime.strptime(self.current_booking["time"], "%H:%M").time()
            
            # Check availability
            is_available = await self.db.check_availability(
                self.current_booking["doctor"], 
                appointment_date, 
                appointment_time
            )
            
            if not is_available:
                return f"I'm sorry, {self.current_booking['doctor']} is not available at {self.current_booking['time']} on {self.current_booking['date']}. Would you like to try a different time?"
            
            # Create appointment
            appointment_data = {
                "patient_id": f"patient_{hash(self.current_booking['patient_name'])}",
                "patient_name": self.current_booking["patient_name"],
                "doctor": self.current_booking["doctor"],
                "date": appointment_date,
                "time": appointment_time,
                "status": AppointmentStatus.SCHEDULED,
                "created_at": datetime.utcnow(),
                "updated_at": datetime.utcnow()
            }
            
            appointment_id = await self.db.create_appointment(appointment_data)
            
            # Clear current booking
            self.current_booking.clear()
            
            return f"Perfect! I've booked your appointment with {appointment_data['doctor']} for {appointment_date.strftime('%B %d, %Y')} at {appointment_time.strftime('%I:%M %p')}. Your appointment is confirmed!"
        
        except Exception as e:
            print(f"Booking error: {e}")
            return "I'm sorry, there was an error processing your booking. Could you please try again?"
    
    async def _handle_reschedule(self, entities: dict) -> str:
        return "To reschedule your appointment, please provide your current appointment details and your preferred new date and time."
    
    async def _handle_cancellation(self, entities: dict) -> str:
        return "To cancel your appointment, please provide your appointment details or patient name."
    
    async def _handle_query(self, entities: dict) -> str:
        patient_name = entities.get("patient_name")
        doctor = entities.get("doctor_name")
        
        if patient_name or doctor:
            try:
                appointments = await self.db.get_appointments(
                    patient_id=f"patient_{hash(patient_name)}" if patient_name else None,
                    doctor=doctor
                )
                
                if not appointments:
                    return "I couldn't find any appointments matching your criteria."
                
                response = "Here are the appointments I found:\n"
                for apt in appointments[:3]:  # Limit to 3 appointments
                    apt_date = apt["date"].strftime("%B %d, %Y")
                    apt_time = apt["time"].strftime("%I:%M %p")
                    response += f"- {apt['patient_name']} with {apt['doctor']} on {apt_date} at {apt_time}\n"
                
                return response
            except Exception as e:
                print(f"Query error: {e}")
                return "I'm sorry, I couldn't retrieve the appointment information right now."
        
        return "What would you like to know about your appointments?"

# ================================
# 7. FASTAPI APPLICATION
# ================================

app = FastAPI(title="DocTalk AI", version="1.0.0")

# CORS middleware
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Global instances
db_manager = DatabaseManager()
intent_processor = None
tts = None
voice_agent = None

@app.on_event("startup")
async def startup_event():
    global intent_processor, tts, voice_agent
    
    await db_manager.connect()
    
    # Initialize services with API keys from environment
    intent_processor = IntentProcessor(os.getenv("GEMINI_API_KEY"))
    tts = ElevenLabsTTS(os.getenv("ELEVENLABS_API_KEY"))
    voice_agent = VoiceAgent(db_manager, intent_processor, tts)

# REST API Endpoints
@app.get("/")
async def root():
    return {"message": "DocTalk AI - Real-Time GP Booking Voice Agent"}

@app.get("/appointments")
async def get_appointments(patient_id: str = None, doctor: str = None):
    try:
        appointments = await db_manager.get_appointments(patient_id, doctor)
        return {"appointments": appointments}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@app.post("/appointments")
async def create_appointment(appointment: AppointmentRequest):
    try:
        from datetime import datetime
        appointment_data = {
            "patient_id": f"patient_{hash(appointment.patient_name)}",
            "patient_name": appointment.patient_name,
            "doctor": appointment.doctor,
            "date": datetime.strptime(appointment.date, "%Y-%m-%d").date(),
            "time": datetime.strptime(appointment.time, "%H:%M").time(),
            "status": AppointmentStatus.SCHEDULED,
            "created_at": datetime.utcnow(),
            "updated_at": datetime.utcnow()
        }
        
        appointment_id = await db_manager.create_appointment(appointment_data)
        return {"appointment_id": appointment_id, "message": "Appointment created successfully"}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

# WebSocket for real-time voice interaction
@app.websocket("/ws/voice")
async def voice_websocket(websocket: WebSocket):
    await websocket.accept()
    
    try:
        # Initialize Deepgram STT
        deepgram_stt = DeepgramSTT(os.getenv("DEEPGRAM_API_KEY"))
        
        async def on_transcript(transcript):
            print(f"Received transcript: {transcript}")
            
            # Process with voice agent
            response_text, audio_data = await voice_agent.process_message(transcript)
            
            # Send response back to client
            await websocket.send_json({
                "type": "transcript",
                "text": transcript
            })
            
            await websocket.send_json({
                "type": "response",
                "text": response_text,
                "audio": base64.b64encode(audio_data).decode() if audio_data else None
            })
        
        # Start Deepgram streaming
        await deepgram_stt.start_streaming(websocket, on_transcript)
        
    except WebSocketDisconnect:
        print("WebSocket disconnected")
    except Exception as e:
        print(f"WebSocket error: {e}")
        await websocket.close()

# Built-in HTML Demo
@app.get("/demo")
async def demo():
    html_content = open("templates/demo.html", "r").read()
    return HTMLResponse(content=html_content)

# ================================
# 8. MAIN ENTRY POINT
# ================================

if __name__ == "__main__":
    # Create .env file template if it doesn't exist
    env_template = """
# DocTalk AI Environment Variables
DEEPGRAM_API_KEY=your_deepgram_api_key_here
GEMINI_API_KEY=your_gemini_api_key_here
ELEVENLABS_API_KEY=your_elevenlabs_api_key_here
MONGODB_URL=mongodb://localhost:27017
"""
    
    if not os.path.exists(".env"):
        with open(".env", "w") as f:
            f.write(env_template)
        print("Created .env file template. Please add your API keys.")
    
    print("Starting DocTalk AI server...")
    print("Demo available at: http://localhost:8000/demo")
    print("API docs at: http://localhost:8000/docs")
    
    uvicorn.run(app, host="localhost", port=8000)