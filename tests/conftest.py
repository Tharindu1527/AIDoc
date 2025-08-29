# tests/conftest.py - Pytest Configuration and Fixtures

import pytest
import asyncio
import os
from unittest.mock import patch, Mock, AsyncMock
from datetime import date, time, datetime
import sys

# Add parent directory to path to import modules
sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

# Set test environment variables
os.environ['DEEPGRAM_API_KEY'] = 'test_deepgram_key'
os.environ['GEMINI_API_KEY'] = 'test_gemini_key'
os.environ['ELEVENLABS_API_KEY'] = 'test_elevenlabs_key'
os.environ['MONGODB_URL'] = 'mongodb://localhost:27017/test_doctalk_ai'

from main import (
    DatabaseManager, 
    IntentProcessor, 
    ElevenLabsTTS, 
    VoiceAgent,
    Intent,
    IntentResponse,
    AppointmentStatus
)

# ================================
# PYTEST CONFIGURATION
# ================================

@pytest.fixture(scope="session")
def event_loop():
    """Create an instance of the default event loop for the test session."""
    loop = asyncio.get_event_loop_policy().new_event_loop()
    yield loop
    loop.close()

def pytest_configure(config):
    """Configure pytest with custom markers."""
    config.addinivalue_line(
        "markers", "asyncio: mark test as asyncio coroutine"
    )
    config.addinivalue_line(
        "markers", "unit: mark test as unit test"
    )
    config.addinivalue_line(
        "markers", "integration: mark test as integration test"
    )
    config.addinivalue_line(
        "markers", "slow: mark test as slow running"
    )

# ================================
# MOCK FIXTURES
# ================================

@pytest.fixture(autouse=True)
def mock_external_apis():
    """Automatically mock external API calls for all tests."""
    with patch('google.generativeai.GenerativeModel') as mock_gemini, \
         patch('deepgram.Deepgram') as mock_deepgram, \
         patch('elevenlabs.generate') as mock_elevenlabs, \
         patch('motor.motor_asyncio.AsyncIOMotorClient') as mock_mongo:
        
        # Configure default mock behaviors
        mock_gemini.return_value.generate_content.return_value.text = '{"intent": "greeting", "entities": {}, "confidence": 0.9, "response_text": "Hello!"}'
        mock_elevenlabs.return_value = b"fake_audio_data"
        
        yield {
            'gemini': mock_gemini,
            'deepgram': mock_deepgram,
            'elevenlabs': mock_elevenlabs,
            'mongo': mock_mongo
        }

# ================================
# DATABASE FIXTURES
# ================================

@pytest.fixture
def mock_db_manager():
    """Mock database manager with common operations."""
    db = Mock(spec=DatabaseManager)
    db.connect = AsyncMock()
    db.check_availability = AsyncMock(return_value=True)
    db.create_appointment = AsyncMock(return_value="appointment_123")
    db.get_appointments = AsyncMock(return_value=[])
    db.update_appointment = AsyncMock(return_value=True)
    db.delete_appointment = AsyncMock(return_value=True)
    return db

@pytest.fixture
def sample_appointment_data():
    """Sample appointment data for testing."""
    return {
        "patient_id": "patient_123",
        "patient_name": "John Doe",
        "doctor": "Dr. Smith",
        "date": date(2024, 12, 1),
        "time": time(10, 0),
        "status": AppointmentStatus.SCHEDULED,
        "created_at": datetime.utcnow(),
        "updated_at": datetime.utcnow()
    }

@pytest.fixture
def sample_appointments_list():
    """Sample list of appointments for testing."""
    return [
        {
            "_id": "appointment_1",
            "patient_id": "patient_123",
            "patient_name": "John Doe",
            "doctor": "Dr. Smith",
            "date": date(2024, 12, 1),
            "time": time(10, 0),
            "status": "scheduled"
        },
        {
            "_id": "appointment_2",
            "patient_id": "patient_456",
            "patient_name": "Jane Smith",
            "doctor": "Dr. Johnson",
            "date": date(2024, 12, 2),
            "time": time(14, 30),
            "status": "scheduled"
        }
    ]

# ================================
# INTENT PROCESSING FIXTURES
# ================================

@pytest.fixture
def mock_intent_processor():
    """Mock intent processor with configurable responses."""
    processor = Mock(spec=IntentProcessor)
    processor.process_intent = AsyncMock()
    return processor

@pytest.fixture
def sample_intent_responses():
    """Sample intent responses for different scenarios."""
    return {
        'greeting': IntentResponse(
            intent=Intent.GREETING,
            entities={},
            confidence=0.9,
            response_text="Hello! How can I help you today?"
        ),
        'booking': IntentResponse(
            intent=Intent.BOOK,
            entities={
                "doctor_name": "Dr. Smith",
                "date": "2024-12-01",
                "time": "10:00",
                "patient_name": "John Doe"
            },
            confidence=0.8,
            response_text="I can help you book that appointment."
        ),
        'incomplete_booking': IntentResponse(
            intent=Intent.BOOK,
            entities={"doctor_name": "Dr. Smith"},
            confidence=0.7,
            response_text="I need more information to book your appointment."
        ),
        'query': IntentResponse(
            intent=Intent.QUERY,
            entities={"patient_name": "John Doe"},
            confidence=0.8,
            response_text="Let me check your appointments."
        ),
        'unclear': IntentResponse(
            intent=Intent.UNCLEAR,
            entities={},
            confidence=0.3,
            response_text="I'm not sure what you mean. Could you please clarify?"
        )
    }

# ================================
# TTS FIXTURES
# ================================

@pytest.fixture
def mock_tts():
    """Mock TTS with audio generation."""
    tts = Mock(spec=ElevenLabsTTS)
    tts.generate_speech = AsyncMock(return_value=b"fake_audio_data")
    tts.generate_speech_streaming = AsyncMock()
    return tts

# ================================
# VOICE AGENT FIXTURES
# ================================

@pytest.fixture
def voice_agent(mock_db_manager, mock_intent_processor, mock_tts):
    """Voice agent with mocked dependencies."""
    agent = VoiceAgent(mock_db_manager, mock_intent_processor, mock_tts)
    agent.conversation_context = []
    agent.current_booking = {}
    return agent

@pytest.fixture
def voice_agent_with_context(voice_agent):
    """Voice agent with conversation context."""
    voice_agent.conversation_context = [
        {"role": "user", "content": "Hello"},
        {"role": "assistant", "content": "Hi! How can I help you?"},
        {"role": "user", "content": "I want to book an appointment"}
    ]
    return voice_agent

# ================================
# INTEGRATION TEST FIXTURES
# ================================

@pytest.fixture
def integration_test_data():
    """Data for integration tests."""
    return {
        'test_transcript': "I want to book an appointment with Dr. Smith tomorrow at 10 AM",
        'expected_entities': {
            "doctor_name": "Dr. Smith",
            "date": "2024-12-02",  # Assuming tomorrow
            "time": "10:00",
            "patient_name": None
        },
        'booking_flow_messages': [
            "I want to see Dr. Smith",
            "My name is John Doe",
            "Tomorrow at 10 AM would be perfect"
        ]
    }

# ================================
# API TEST FIXTURES
# ================================

@pytest.fixture
def test_client():
    """FastAPI test client."""
    from fastapi.testclient import TestClient
    from main import app
    return TestClient(app)

@pytest.fixture
def sample_appointment_request():
    """Sample appointment request for API testing."""
    return {
        "patient_name": "John Doe",
        "doctor": "Dr. Smith",
        "date": "2024-12-01",
        "time": "10:00"
    }

# ================================
# WEBSOCKET TEST FIXTURES
# ================================

@pytest.fixture
def mock_websocket():
    """Mock WebSocket for testing."""
    websocket = Mock()
    websocket.accept = AsyncMock()
    websocket.send_json = AsyncMock()
    websocket.close = AsyncMock()
    return websocket

# ================================
# AUDIO TEST FIXTURES
# ================================

@pytest.fixture
def sample_audio_data():
    """Sample audio data for testing."""
    return b"fake_audio_chunk_data"

@pytest.fixture
def mock_audio_stream():
    """Mock audio stream for testing."""
    stream = Mock()
    stream.getTracks.return_value = [Mock()]
    return stream

# ================================
# ERROR HANDLING FIXTURES
# ================================

@pytest.fixture
def api_error_scenarios():
    """Common API error scenarios for testing."""
    return {
        'invalid_gemini_response': '{"invalid": "json"',
        'network_error': ConnectionError("Network connection failed"),
        'timeout_error': TimeoutError("Request timed out"),
        'auth_error': Exception("Authentication failed")
    }

# ================================
# CLEANUP FIXTURES
# ================================

@pytest.fixture(autouse=True)
def cleanup_after_test():
    """Cleanup resources after each test."""
    yield
    # Reset any global state if needed
    import gc
    gc.collect()

# ================================
# PARAMETRIZED FIXTURES
# ================================

@pytest.fixture(params=[
    "Dr. Smith",
    "Dr. Johnson", 
    "Dr. Brown",
    "Dr. Williams"
])
def doctor_names(request):
    """Parametrized doctor names for testing."""
    return request.param

@pytest.fixture(params=[
    ("2024-12-01", "10:00"),
    ("2024-12-02", "14:30"),
    ("2024-12-03", "09:15"),
    ("2024-12-05", "16:45")
])
def appointment_slots(request):
    """Parametrized appointment date/time slots."""
    return request.param

# ================================
# ASYNC HELPER FIXTURES
# ================================

@pytest.fixture
def async_test_timeout():
    """Default timeout for async tests."""
    return 30.0  # seconds

@pytest.fixture
def mock_async_context():
    """Mock async context manager."""
    context = Mock()
    context.__aenter__ = AsyncMock(return_value=context)
    context.__aexit__ = AsyncMock(return_value=None)
    return context

# ================================
# LOGGING FIXTURES
# ================================

@pytest.fixture
def capture_logs():
    """Capture logs during testing."""
    import logging
    import io
    
    log_capture = io.StringIO()
    handler = logging.StreamHandler(log_capture)
    logger = logging.getLogger()
    logger.addHandler(handler)
    logger.setLevel(logging.DEBUG)
    
    yield log_capture
    
    logger.removeHandler(handler)

# ================================
# PERFORMANCE TEST FIXTURES
# ================================

@pytest.fixture
def performance_test_config():
    """Configuration for performance tests."""
    return {
        'max_response_time': 2.0,  # seconds
        'max_memory_usage': 100,   # MB
        'concurrent_users': 10,
        'test_duration': 30        # seconds
    }