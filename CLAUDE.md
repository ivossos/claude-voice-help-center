# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Development Commands

### Running the Application
```bash
python main.py
```
The server starts on port 8002 by default (configurable in `config.py`).

### Installing Dependencies
```bash
pip install -r requirements.txt
```

### Environment Setup
Copy `.env.example` to `.env` and configure your API keys:
```bash
cp .env.example .env
```

Required environment variables:
- `OPENAI_API_KEY`: OpenAI API key for Real Time API access
- Optional external API keys for integrations (CPF_API_KEY, TICKET_API_KEY, etc.)

## Architecture Overview

This is an intelligent call center system built with FastAPI that integrates OpenAI's Real Time API with specialized AI agents.

### Core Components

**Main Application (`main.py`)**
- FastAPI server with WebSocket support for real-time communication
- Session management for active connections
- Test interface at `/test` endpoint

**Real-time Handler (`realtime_handler.py`)**
- Interface layer with OpenAI Real Time API
- Handles voice processing and WebSocket communication with OpenAI

**Agent System**
- **Agent Orchestrator** (`agent_orchestrator.py`, `enhanced_orchestrator.py`): Coordinates all AI agents and manages conversation flow
- **Problem Classifier** (`agents/problem_classifier.py`): Classifies customer problems and extracts intents/entities
- **CPF Agent** (`agents/cpf_agent.py`): Handles customer data lookup and validation
- **Ticket Agent** (`agents/ticket_agent.py`): Creates and manages support tickets
- **Base Agent** (`agents/base_agent.py`): Common functionality for all agents

**Configuration (`config.py`)**
- Centralized settings using Pydantic Settings
- OpenAI model configuration (currently using `gpt-4o-realtime-preview-2024-12-17`)
- Voice settings and thresholds for human transfer

### Key Architectural Patterns

**Agent Coordination**: The system uses an orchestrator pattern where `AgentOrchestrator` coordinates multiple specialized agents based on conversation context and classification results.

**Session Context**: Each WebSocket session maintains context including client data, conversation history, and transfer state through the `SessionContext` model.

**Real-time Processing**: The application processes voice input through OpenAI's Real Time API and coordinates with AI agents to provide intelligent responses.

## Integration Points

The system is designed to integrate with external APIs:
- CPF validation services
- Ticketing systems (Zendesk, ServiceNow, etc.)
- SMS/Email providers
- Knowledge base systems

Integration implementations are in the `integrations/` directory.

## Testing

Access the web interface at `http://localhost:8002/test` for testing WebSocket functionality.

Available endpoints:
- `GET /` - API information and active sessions
- `GET /health` - Health check
- `GET /sessions` - List active sessions
- `WebSocket /ws/{session_id}` - Main communication endpoint

## Configuration Notes

The system uses Portuguese language by default and is configured for Brazilian CPF validation patterns. Voice model is set to "alloy" but can be changed in `config.py`.

Human transfer threshold is set to 0.3 - adjust based on confidence requirements for escalation.