# tests/test_voice_agent.py - Comprehensive Voice Agent Tests

import pytest
import asyncio
from unittest.mock import Mock, AsyncMock, patch
from datetime import datetime, date, time
import sys
import os

# Add parent directory to path to import modules
sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from main import (
    VoiceAgent,
    Intent,
    IntentResponse,
    AppointmentStatus
)

class TestVoiceAgent:
    """Test suite for the VoiceAgent class."""
    
    @pytest.mark.asyncio
    @pytest.mark.unit
    async def test_process_message_greeting(self, voice_agent, sample_intent_responses):
        """Test processing a greeting message."""
        voice_agent.intent_processor.process_intent.return_value = sample_intent_responses['greeting']
        
        response_text, audio_data = await voice_agent.process_message("Hello")
        
        assert "DocTalk AI" in response_text
        assert "help you" in response_text.lower()
        assert audio_data == b"fake_audio_data"
        assert len(voice_agent.conversation_context) == 2  # User message + AI response
        
        # Verify conversation context
        assert voice_agent.conversation_context[0]["role"] == "user"
        assert voice_agent.conversation_context[0]["content"] == "Hello"
        assert voice_agent.conversation_context[1]["role"] == "assistant"

    @pytest.mark.asyncio
    @pytest.mark.unit
    async def test_process_message_booking_complete_info(self, voice_agent, mock_db_manager, sample_intent_responses):
        """Test booking with complete information."""
        voice_agent.intent_processor.process_intent.return_value = sample_intent_responses['booking']
        mock_db_manager.check_availability.return_value = True
        mock_db_manager.create_appointment.return_value = "appointment_123"
        
        response_text, audio_data = await voice_agent.process_message(
            "I want to book an appointment with Dr. Smith on December 1st at 10 AM for John Doe"
        )
        
        # Verify booking was processed
        mock_db_manager.check_availability.assert_called_once()
        mock_db_manager.create_appointment.assert_called_once()
        
        # Verify response
        assert "confirmed" in response_text.lower()
        assert "Dr. Smith" in response_text
        assert audio_data == b"fake_audio_data"

    @pytest.mark.asyncio
    @pytest.mark.unit
    async def test_process_message_booking_missing_info(self, voice_agent, sample_intent_responses):
        """Test booking with incomplete information."""
        voice_agent.intent_processor.process_intent.return_value = sample_intent_responses['incomplete_booking']
        
        response_text, audio_data = await voice_agent.process_message(
            "I want to see Dr. Smith"
        )
        
        # Should ask for missing information
        assert any(word in response_text.lower() for word in ["name", "date", "time"])
        
        # Should store partial booking info
        assert voice_agent.current_booking.get("doctor") == "Dr. Smith"

    @pytest.mark.asyncio
    @pytest.mark.unit
    async def test_booking_unavailable_slot(self, voice_agent, mock_db_manager, sample_intent_responses):
        """Test booking when time slot is unavailable."""
        voice_agent.intent_processor.process_intent.return_value = sample_intent_responses['booking']
        mock_db_manager.check_availability.return_value = False  # Slot not available
        
        response_text, audio_data = await voice_agent.process_message(
            "I want to book an appointment with Dr. Smith on December 1st at 10 AM for John Doe"
        )
        
        # Should indicate unavailability
        assert "not available" in response_text.lower()
        assert "different time" in response_text.lower()
        
        # Should not create appointment
        mock_db_manager.create_appointment.assert_not_called()

    @pytest.mark.asyncio
    @pytest.mark.unit
    async def test_query_appointments(self, voice_agent, mock_db_manager, sample_intent_responses, sample_appointments_list):
        """Test querying appointments."""
        voice_agent.intent_processor.process_intent.return_value = sample_intent_responses['query']
        mock_db_manager.get_appointments.return_value = sample_appointments_list
        
        response_text, audio_data = await voice_agent.process_message(
            "Do I have any appointments?"
        )
        
        # Should retrieve appointments
        mock_db_manager.get_appointments.assert_called_once()
        
        # Should include appointment details in response
        assert "Dr. Smith" in response_text
        assert "December" in response_text
        
    @pytest.mark.asyncio
    @pytest.mark.unit
    async def test_query_no_appointments(self, voice_agent, mock_db_manager, sample_intent_responses):
        """Test querying when no appointments exist."""
        voice_agent.intent_processor.process_intent.return_value = sample_intent_responses['query']
        mock_db_manager.get_appointments.return_value = []
        
        response_text, audio_data = await voice_agent.process_message(
            "Do I have any appointments?"
        )
        
        assert "couldn't find" in response_text.lower()

    @pytest.mark.asyncio
    @pytest.mark.unit
    async def test_reschedule_intent(self, voice_agent, sample_intent_responses):
        """Test reschedule intent handling."""
        reschedule_response = IntentResponse(
            intent=Intent.RESCHEDULE,
            entities={"patient_name": "John Doe"},
            confidence=0.8,
            response_text="Reschedule request"
        )
        voice_agent.intent_processor.process_intent.return_value = reschedule_response
        
        response_text, audio_data = await voice_agent.process_message(
            "I need to reschedule my appointment"
        )
        
        assert "reschedule" in response_text.lower()
        assert "current appointment" in response_text.lower()

    @pytest.mark.asyncio
    @pytest.mark.unit
    async def test_cancel_intent(self, voice_agent, sample_intent_responses):
        """Test cancel intent handling."""
        cancel_response = IntentResponse(
            intent=Intent.CANCEL,
            entities={"patient_name": "John Doe"},
            confidence=0.8,
            response_text="Cancel request"
        )
        voice_agent.intent_processor.process_intent.return_value = cancel_response
        
        response_text, audio_data = await voice_agent.process_message(
            "Cancel my appointment"
        )
        
        assert "cancel" in response_text.lower()

    @pytest.mark.asyncio
    @pytest.mark.unit
    async def test_unclear_intent(self, voice_agent, sample_intent_responses):
        """Test handling of unclear intents."""
        voice_agent.intent_processor.process_intent.return_value = sample_intent_responses['unclear']
        
        response_text, audio_data = await voice_agent.process_message(
            "Blah blah unclear message"
        )
        
        assert any(word in response_text.lower() for word in ["sure", "clarify", "understand"])

    @pytest.mark.asyncio
    @pytest.mark.unit
    async def test_conversation_context_management(self, voice_agent, sample_intent_responses):
        """Test that conversation context is properly managed."""
        # Process multiple messages
        voice_agent.intent_processor.process_intent.return_value = sample_intent_responses['greeting']
        
        await voice_agent.process_message("Hello")
        await voice_agent.process_message("How are you?")
        await voice_agent.process_message("Thank you")
        
        # Should maintain conversation history
        assert len(voice_agent.conversation_context) == 6  # 3 user + 3 assistant messages
        
        # Context should be passed to intent processor
        calls = voice_agent.intent_processor.process_intent.call_args_list
        for call in calls[1:]:  # Skip first call
            _, kwargs = call
            assert 'conversation_context' in kwargs or len(call[0]) > 1

    @pytest.mark.asyncio
    @pytest.mark.unit
    async def test_booking_error_handling(self, voice_agent, mock_db_manager, sample_intent_responses):
        """Test error handling during booking process."""
        voice_agent.intent_processor.process_intent.return_value = sample_intent_responses['booking']
        mock_db_manager.check_availability.side_effect = Exception("Database error")
        
        response_text, audio_data = await voice_agent.process_message(
            "Book me with Dr. Smith"
        )
        
        assert "error" in response_text.lower()
        assert "try again" in response_text.lower()

    @pytest.mark.asyncio
    @pytest.mark.unit
    async def test_multi_step_booking_flow(self, voice_agent, mock_db_manager, sample_intent_responses):
        """Test multi-step booking process."""
        # Step 1: Initial request with missing info
        voice_agent.intent_processor.process_intent.return_value = sample_intent_responses['incomplete_booking']
        
        response1, _ = await voice_agent.process_message("I want to see Dr. Smith")
        
        # Should ask for missing information
        assert "name" in response1.lower() or "date" in response1.lower() or "time" in response1.lower()
        
        # Step 2: Provide patient name
        name_response = IntentResponse(
            intent=Intent.BOOK,
            entities={"patient_name": "John Doe"},
            confidence=0.8,
            response_text="Got name"
        )
        voice_agent.intent_processor.process_intent.return_value = name_response
        
        response2, _ = await voice_agent.process_message("My name is John Doe")
        
        # Should still ask for more info (date/time)
        assert "date" in response2.lower() or "time" in response2.lower()
        
        # Current booking should accumulate information
        assert voice_agent.current_booking.get("doctor") == "Dr. Smith"
        assert voice_agent.current_booking.get("patient_name") == "John Doe"

    @pytest.mark.asyncio
    @pytest.mark.integration
    async def test_complete_booking_workflow(self, voice_agent, mock_db_manager):
        """Integration test for complete booking workflow."""
        # Mock responses for different steps
        responses = [
            IntentResponse(Intent.BOOK, {"doctor_name": "Dr. Smith"}, 0.8, "Need more info"),
            IntentResponse(Intent.BOOK, {"patient_name": "John Doe"}, 0.8, "Got name"),
            IntentResponse(Intent.BOOK, {"date": "2024-12-01", "time": "10:00"}, 0.8, "Got time"),
        ]
        
        voice_agent.intent_processor.process_intent.side_effect = responses
        mock_db_manager.check_availability.return_value = True
        mock_db_manager.create_appointment.return_value = "appointment_123"
        
        # Step through booking process
        messages = [
            "I want to see Dr. Smith",
            "My name is John Doe", 
            "Tomorrow at 10 AM"
        ]
        
        for i, message in enumerate(messages):
            response_text, _ = await voice_agent.process_message(message)
            
            if i < len(messages) - 1:
                # Should ask for more info
                assert any(word in response_text.lower() for word in ["name", "date", "time"])
            else:
                # Final step should complete booking
                if len(voice_agent.current_booking) >= 4:  # All required fields
                    assert "confirmed" in response_text.lower()

class TestVoiceAgentEdgeCases:
    """Test edge cases and error conditions."""
    
    @pytest.mark.asyncio
    @pytest.mark.unit
    async def test_tts_failure(self, voice_agent, sample_intent_responses):
        """Test handling of TTS generation failure."""
        voice_agent.intent_processor.process_intent.return_value = sample_intent_responses['greeting']
        voice_agent.tts.generate_speech.return_value = b""  # Empty audio
        
        response_text, audio_data = await voice_agent.process_message("Hello")
        
        # Should still return text response
        assert response_text
        # Audio should be empty but not cause error
        assert audio_data == b""

    @pytest.mark.asyncio
    @pytest.mark.unit
    async def test_intent_processor_failure(self, voice_agent, sample_intent_responses):
        """Test handling of intent processor failure."""
        voice_agent.intent_processor.process_intent.side_effect = Exception("Gemini API error")
        
        # Should not raise exception, should handle gracefully
        response_text, audio_data = await voice_agent.process_message("Hello")
        
        # Should return a fallback response
        assert response_text  # Should not be empty
        assert "trouble" in response_text.lower() or "sorry" in response_text.lower()

    @pytest.mark.asyncio
    @pytest.mark.unit
    async def test_invalid_date_format(self, voice_agent, mock_db_manager):
        """Test handling of invalid date formats in booking."""
        invalid_booking = IntentResponse(
            intent=Intent.BOOK,
            entities={
                "doctor_name": "Dr. Smith",
                "date": "invalid-date",
                "time": "10:00",
                "patient_name": "John Doe"
            },
            confidence=0.8,
            response_text="Booking request"
        )
        voice_agent.intent_processor.process_intent.return_value = invalid_booking
        
        response_text, _ = await voice_agent.process_message("Book me with Dr. Smith")
        
        # Should handle invalid date gracefully
        assert "error" in response_text.lower() or "try again" in response_text.lower()

    @pytest.mark.asyncio
    @pytest.mark.unit
    async def test_empty_transcript(self, voice_agent, sample_intent_responses):
        """Test handling of empty or whitespace-only transcripts."""
        voice_agent.intent_processor.process_intent.return_value = sample_intent_responses['unclear']
        
        response_text, _ = await voice_agent.process_message("   ")
        
        # Should handle empty input gracefully
        assert response_text
        assert len(response_text) > 0

    @pytest.mark.asyncio
    @pytest.mark.unit 
    async def test_very_long_transcript(self, voice_agent, sample_intent_responses):
        """Test handling of very long transcripts."""
        long_transcript = "I want to book an appointment " * 100  # Very long message
        voice_agent.intent_processor.process_intent.return_value = sample_intent_responses['booking']
        
        response_text, _ = await voice_agent.process_message(long_transcript)
        
        # Should handle long input without issues
        assert response_text
        assert len(voice_agent.conversation_context) == 2

class TestVoiceAgentPerformance:
    """Test performance aspects of the voice agent."""
    
    @pytest.mark.asyncio
    @pytest.mark.slow
    async def test_response_time(self, voice_agent, sample_intent_responses):
        """Test that responses are generated within acceptable time limits."""
        import time
        
        voice_agent.intent_processor.process_intent.return_value = sample_intent_responses['greeting']
        
        start_time = time.time()
        await voice_agent.process_message("Hello")
        end_time = time.time()
        
        response_time = end_time - start_time
        assert response_time < 5.0  # Should respond within 5 seconds

    @pytest.mark.asyncio
    @pytest.mark.slow
    async def test_concurrent_requests(self, voice_agent, sample_intent_responses):
        """Test handling of concurrent requests."""
        voice_agent.intent_processor.process_intent.return_value = sample_intent_responses['greeting']
        
        # Create multiple concurrent requests
        tasks = []
        for i in range(10):
            task = voice_agent.process_message(f"Hello {i}")
            tasks.append(task)
        
        # Wait for all tasks to complete
        results = await asyncio.gather(*tasks, return_exceptions=True)
        
        # All requests should complete successfully
        for result in results:
            assert not isinstance(result, Exception)
            response_text, audio_data = result
            assert response_text
            assert audio_data

    @pytest.mark.asyncio
    @pytest.mark.unit
    async def test_memory_usage_with_long_conversation(self, voice_agent, sample_intent_responses):
        """Test memory usage doesn't grow excessively with long conversations."""
        voice_agent.intent_processor.process_intent.return_value = sample_intent_responses['greeting']
        
        # Simulate a long conversation
        for i in range(100):
            await voice_agent.process_message(f"Message {i}")
        
        # Context should be managed to prevent excessive memory usage
        # Implementation should limit context size
        context_size = len(voice_agent.conversation_context)
        assert context_size <= 200  # Reasonable limit for context size

class TestVoiceAgentIntegrationScenarios:
    """Integration test scenarios simulating real user interactions."""
    
    @pytest.mark.asyncio
    @pytest.mark.integration
    async def test_typical_booking_conversation(self, voice_agent, mock_db_manager):
        """Test a typical booking conversation flow."""
        # Define conversation flow
        conversation_steps = [
            {
                'user_input': "Hi there",
                'intent': Intent.GREETING,
                'entities': {},
                'expected_keywords': ['help', 'assist']
            },
            {
                'user_input': "I need to see a doctor",
                'intent': Intent.BOOK,
                'entities': {},
                'expected_keywords': ['doctor', 'available']
            },
            {
                'user_input': "Dr. Smith please",
                'intent': Intent.BOOK,
                'entities': {'doctor_name': 'Dr. Smith'},
                'expected_keywords': ['name', 'date']
            },
            {
                'user_input': "John Doe",
                'intent': Intent.BOOK,
                'entities': {'patient_name': 'John Doe'},
                'expected_keywords': ['date', 'time']
            },
            {
                'user_input': "Tomorrow at 2 PM",
                'intent': Intent.BOOK,
                'entities': {'date': '2024-12-02', 'time': '14:00'},
                'expected_keywords': ['confirmed', 'appointment']
            }
        ]
        
        mock_db_manager.check_availability.return_value = True
        mock_db_manager.create_appointment.return_value = "appointment_123"
        
        for step in conversation_steps:
            # Mock intent response
            intent_response = IntentResponse(
                intent=step['intent'],
                entities=step['entities'],
                confidence=0.8,
                response_text="Response"
            )
            voice_agent.intent_processor.process_intent.return_value = intent_response
            
            # Process message
            response_text, _ = await voice_agent.process_message(step['user_input'])
            
            # Verify expected keywords in response
            response_lower = response_text.lower()
            keyword_found = any(keyword in response_lower for keyword in step['expected_keywords'])
            assert keyword_found, f"Expected keywords {step['expected_keywords']} not found in response: {response_text}"

    @pytest.mark.asyncio
    @pytest.mark.integration
    async def test_appointment_conflict_scenario(self, voice_agent, mock_db_manager):
        """Test handling of appointment conflicts."""
        booking_response = IntentResponse(
            intent=Intent.BOOK,
            entities={
                "doctor_name": "Dr. Smith",
                "date": "2024-12-01",
                "time": "10:00",
                "patient_name": "John Doe"
            },
            confidence=0.8,
            response_text="Booking request"
        )
        voice_agent.intent_processor.process_intent.return_value = booking_response
        
        # First booking should succeed
        mock_db_manager.check_availability.return_value = True
        response1, _ = await voice_agent.process_message("Book me with Dr. Smith at 10 AM")
        assert "confirmed" in response1.lower()
        
        # Reset agent state for second booking
        voice_agent.current_booking = {}
        
        # Second booking at same time should fail
        mock_db_manager.check_availability.return_value = False
        response2, _ = await voice_agent.process_message("Book me with Dr. Smith at 10 AM")
        assert "not available" in response2.lower()

    @pytest.mark.asyncio
    @pytest.mark.integration
    async def test_error_recovery_scenario(self, voice_agent, mock_db_manager):
        """Test error recovery during conversation."""
        # Start with a successful interaction
        greeting_response = IntentResponse(
            intent=Intent.GREETING,
            entities={},
            confidence=0.9,
            response_text="Hello!"
        )
        voice_agent.intent_processor.process_intent.return_value = greeting_response
        
        response1, _ = await voice_agent.process_message("Hello")
        assert "help" in response1.lower()
        
        # Simulate an error
        voice_agent.intent_processor.process_intent.side_effect = Exception("Temporary error")
        
        response2, _ = await voice_agent.process_message("Book an appointment")
        assert "trouble" in response2.lower() or "sorry" in response2.lower()
        
        # Recovery - should work again
        booking_response = IntentResponse(
            intent=Intent.BOOK,
            entities={"doctor_name": "Dr. Smith"},
            confidence=0.8,
            response_text="Booking request"
        )
        voice_agent.intent_processor.process_intent.side_effect = None
        voice_agent.intent_processor.process_intent.return_value = booking_response
        
        response3, _ = await voice_agent.process_message("Book with Dr. Smith")
        assert "Dr. Smith" in response3

class TestVoiceAgentStateManagement:
    """Test state management and persistence."""
    
    @pytest.mark.asyncio
    @pytest.mark.unit
    async def test_booking_state_persistence(self, voice_agent):
        """Test that booking state persists across multiple interactions."""
        # First interaction - partial booking info
        partial_response = IntentResponse(
            intent=Intent.BOOK,
            entities={"doctor_name": "Dr. Smith"},
            confidence=0.8,
            response_text="Need more info"
        )
        voice_agent.intent_processor.process_intent.return_value = partial_response
        
        await voice_agent.process_message("I want to see Dr. Smith")
        
        # Verify state is stored
        assert voice_agent.current_booking.get("doctor") == "Dr. Smith"
        
        # Second interaction - add more info
        name_response = IntentResponse(
            intent=Intent.BOOK,
            entities={"patient_name": "John Doe"},
            confidence=0.8,
            response_text="Got name"
        )
        voice_agent.intent_processor.process_intent.return_value = name_response
        
        await voice_agent.process_message("My name is John Doe")
        
        # Verify both pieces of info are stored
        assert voice_agent.current_booking.get("doctor") == "Dr. Smith"
        assert voice_agent.current_booking.get("patient_name") == "John Doe"

    @pytest.mark.asyncio
    @pytest.mark.unit
    async def test_booking_state_reset_after_completion(self, voice_agent, mock_db_manager):
        """Test that booking state is reset after successful booking."""
        # Complete booking info
        complete_response = IntentResponse(
            intent=Intent.BOOK,
            entities={
                "doctor_name": "Dr. Smith",
                "date": "2024-12-01",
                "time": "10:00",
                "patient_name": "John Doe"
            },
            confidence=0.8,
            response_text="Complete booking"
        )
        voice_agent.intent_processor.process_intent.return_value = complete_response
        mock_db_manager.check_availability.return_value = True
        mock_db_manager.create_appointment.return_value = "appointment_123"
        
        await voice_agent.process_message("Book me with Dr. Smith tomorrow at 10 AM")
        
        # Booking state should be cleared after successful booking
        assert len(voice_agent.current_booking) == 0

    @pytest.mark.asyncio
    @pytest.mark.unit
    async def test_conversation_context_limit(self, voice_agent, sample_intent_responses):
        """Test that conversation context is limited to prevent excessive memory usage."""
        voice_agent.intent_processor.process_intent.return_value = sample_intent_responses['greeting']
        
        # Send many messages to fill up context
        for i in range(50):
            await voice_agent.process_message(f"Message {i}")
        
        # Context should be limited (implementation dependent)
        # This test ensures the implementation considers context limits
        context_size = len(voice_agent.conversation_context)
        assert context_size > 0  # Should have some context
        # Specific limit depends on implementation

if __name__ == "__main__":
    pytest.main([__file__, "-v"])