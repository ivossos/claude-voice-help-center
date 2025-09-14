import asyncio
import uuid
from typing import Dict, Set
from fastapi import FastAPI, WebSocket, WebSocketDisconnect, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import HTMLResponse
import uvicorn
from loguru import logger
import json
from contextlib import asynccontextmanager

from config import settings
from realtime_handler import RealtimeHandler
from enhanced_orchestrator import EnhancedOrchestrator as AgentOrchestrator

# Configuração do FastAPI com lifespan para startup/shutdown
@asynccontextmanager
async def lifespan(app: FastAPI):
    # Startup logic
    logger.info("🚀 Call Center Real Time API iniciando...")
    logger.info("📊 Configurações:")
    logger.info(f"   - Host: {settings.host}:{settings.port}")
    logger.info(f"   - OpenAI Model: {settings.openai_model}")
    logger.info(f"   - Voice: {settings.voice}")
    logger.info(f"   - Debug: {settings.debug}")
    if not settings.openai_api_key:
        logger.warning("⚠️  OPENAI_API_KEY não configurada!")
    logger.info("✅ Call Center Real Time API pronto!")

    yield

    # Shutdown logic
    logger.info("🛑 Finalizando Call Center Real Time API...")
    for session_id, handler in list(active_sessions.items()):
        try:
            await handler._cleanup()
        except Exception as e:
            logger.error(f"Erro ao finalizar sessão {session_id}: {e}")
    active_sessions.clear()
    connected_clients.clear()
    logger.info("👋 Call Center Real Time API finalizada")

app = FastAPI(
    title="Call Center Real Time API",
    description="Sistema de Call Center com OpenAI Real Time API e AI Agents",
    version="1.0.0",
    lifespan=lifespan
)

# CORS
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Gerenciamento de sessões ativas
active_sessions: Dict[str, RealtimeHandler] = {}
connected_clients: Set[WebSocket] = set()

@app.get("/")
async def root():
    """
    Página inicial com informações da API
    """
    return {
        "message": "Call Center Real Time API",
        "version": "1.0.0",
        "active_sessions": len(active_sessions),
        "endpoints": {
            "websocket": "/ws/{session_id}",
            "health": "/health",
            "sessions": "/sessions"
        }
    }

@app.get("/health")
async def health_check():
    """
    Health check do sistema
    """
    try:
        # Testa conexão básica do orchestrator
        test_orchestrator = AgentOrchestrator()
        await test_orchestrator.close()
        
        return {
            "status": "healthy",
            "active_sessions": len(active_sessions),
            "openai_api_configured": bool(settings.openai_api_key),
            "version": "1.0.0"
        }
    except Exception as e:
        logger.error(f"Health check failed: {e}")
        raise HTTPException(status_code=503, detail=f"Service unhealthy: {str(e)}")

@app.get("/sessions")
async def list_sessions():
    """
    Lista sessões ativas
    """
    return {
        "active_sessions": list(active_sessions.keys()),
        "total": len(active_sessions)
    }

@app.delete("/sessions/{session_id}")
async def terminate_session(session_id: str):
    """
    Termina uma sessão específica
    """
    if session_id in active_sessions:
        handler = active_sessions[session_id]
        await handler._cleanup()
        del active_sessions[session_id]

        # Limpa também no enhanced orchestrator
        try:
            test_orchestrator = AgentOrchestrator()
            await test_orchestrator.cleanup_session(session_id)
            await test_orchestrator.close()
        except Exception as e:
            logger.warning(f"Erro na limpeza do orchestrator para sessão {session_id}: {e}")

        return {"message": f"Sessão {session_id} terminada"}
    else:
        raise HTTPException(status_code=404, detail="Sessão não encontrada")

@app.get("/sessions/{session_id}/status")
async def get_session_status(session_id: str):
    """
    Obtém status detalhado de uma sessão
    """
    try:
        orchestrator = AgentOrchestrator()
        status = await orchestrator.get_session_status(session_id)
        await orchestrator.close()
        return status
    except Exception as e:
        logger.error(f"Erro ao obter status da sessão {session_id}: {e}")
        raise HTTPException(status_code=500, detail=f"Erro interno: {str(e)}")

@app.post("/sessions/{session_id}/handoff")
async def force_handoff(session_id: str, target_agent: str, reason: str = "manual"):
    """
    Força transferência para agente específico
    """
    try:
        # Valida agente de destino
        valid_agents = ["manager", "technical_support", "billing_support", "customer_service"]
        if target_agent not in valid_agents:
            raise HTTPException(status_code=400, detail=f"Agente inválido. Use: {valid_agents}")

        from agents.base_agent import AgentRole
        agent_mapping = {
            "manager": AgentRole.MANAGER,
            "technical_support": AgentRole.TECHNICAL_SUPPORT,
            "billing_support": AgentRole.BILLING_SUPPORT,
            "customer_service": AgentRole.CUSTOMER_SERVICE
        }

        orchestrator = AgentOrchestrator()
        result = await orchestrator.force_handoff(session_id, agent_mapping[target_agent], reason)
        await orchestrator.close()
        return result

    except Exception as e:
        logger.error(f"Erro na transferência forçada: {e}")
        raise HTTPException(status_code=500, detail=f"Erro interno: {str(e)}")

@app.post("/sessions/{session_id}/context")
async def inject_context_data(session_id: str, data_type: str, data: dict):
    """
    Injeta dados estruturados no contexto da sessão
    """
    try:
        orchestrator = AgentOrchestrator()
        success = await orchestrator.inject_context_data(session_id, data_type, data)
        await orchestrator.close()

        if success:
            return {"message": f"Dados {data_type} injetados com sucesso", "session_id": session_id}
        else:
            raise HTTPException(status_code=500, detail="Falha ao injetar dados no contexto")

    except Exception as e:
        logger.error(f"Erro na injeção de contexto: {e}")
        raise HTTPException(status_code=500, detail=f"Erro interno: {str(e)}")

@app.get("/system/stats")
async def get_system_stats():
    """
    Retorna estatísticas do sistema de agentes
    """
    try:
        orchestrator = AgentOrchestrator()
        stats = await orchestrator.get_system_stats()
        await orchestrator.close()
        return stats
    except Exception as e:
        logger.error(f"Erro ao obter estatísticas: {e}")
        raise HTTPException(status_code=500, detail=f"Erro interno: {str(e)}")

@app.websocket("/ws/{session_id}")
async def websocket_endpoint(websocket: WebSocket, session_id: str):
    """
    Endpoint WebSocket principal para conexão com clientes
    """
    await websocket.accept()
    connected_clients.add(websocket)
    
    logger.info(f"Nova conexão WebSocket - Sessão: {session_id}")
    
    try:
        # Cria handler para a sessão
        handler = RealtimeHandler(session_id)
        active_sessions[session_id] = handler
        
        # Envia mensagem de boas-vindas
        welcome_message = {
            "type": "system",
            "message": "Conectado ao Call Center! Como posso ajudá-lo hoje?",
            "session_id": session_id
        }
        await websocket.send_text(json.dumps(welcome_message))
        
        # Inicia processamento da sessão
        await handler.handle_client_connection(websocket)
        
    except WebSocketDisconnect:
        logger.info(f"Cliente desconectou - Sessão: {session_id}")
    except Exception as e:
        logger.error(f"Erro na sessão {session_id}: {e}")
        
        # Envia erro para cliente se ainda conectado
        try:
            error_message = {
                "type": "error",
                "message": "Ocorreu um erro interno. Tente novamente.",
                "session_id": session_id
            }
            await websocket.send_text(json.dumps(error_message))
        except:
            pass
            
    finally:
        # Cleanup
        connected_clients.discard(websocket)
        if session_id in active_sessions:
            await active_sessions[session_id]._cleanup()
            del active_sessions[session_id]
        
        logger.info(f"Sessão {session_id} finalizada")

@app.websocket("/ws")
async def websocket_auto_session(websocket: WebSocket):
    """
    Endpoint WebSocket com geração automática de ID da sessão
    """
    session_id = str(uuid.uuid4())
    await websocket_endpoint(websocket, session_id)


# Página HTML simples para teste
@app.get("/test")
async def get_test_page():
    """
    Página de teste com interface WebSocket
    """
    html_content = """
    <!DOCTYPE html>
    <html>
    <head>
        <title>Call Center Test</title>
        <style>
            body { font-family: Arial, sans-serif; margin: 20px; }
            #messages { border: 1px solid #ccc; height: 400px; overflow-y: scroll; padding: 10px; margin: 10px 0; }
            .message { margin: 5px 0; padding: 5px; border-radius: 3px; }
            .system { background-color: #e3f2fd; }
            .user { background-color: #f3e5f5; }
            .assistant { background-color: #e8f5e8; }
            .error { background-color: #ffebee; color: #c62828; }
            input, button { margin: 5px; padding: 8px; }
            #messageInput { width: 300px; }
        </style>
    </head>
    <body>
        <h1>Call Center Test Interface</h1>
        <div id="status">Desconectado</div>
        <button id="connectBtn" onclick="connect()">Conectar</button>
        <button id="disconnectBtn" onclick="disconnect()" disabled>Desconectar</button>
        
        <div id="messages"></div>
        
        <div>
            <input type="text" id="messageInput" placeholder="Digite sua mensagem..." disabled>
            <button id="sendBtn" onclick="sendMessage()" disabled>Enviar</button>
            <button id="micBtn" onclick="toggleMic()" disabled style="background-color: #f44336; color: white; border: none; border-radius: 50px; width: 50px; height: 50px; cursor: pointer; font-size: 18px;">🎤</button>
            <span id="micStatus">Microfone: OFF</span>
        </div>
        
        <script>
            // Configuração de reprodução de áudio PCM16LE
            const audioContext = new (window.AudioContext || window.webkitAudioContext)();
            function playAudioData(arrayBuffer) {
                // Converte ArrayBuffer PCM16LE para Float32Array
                const data = new Int16Array(arrayBuffer);
                const float32 = new Float32Array(data.length);
                for (let i = 0; i < data.length; i++) {
                    float32[i] = data[i] / 32768;
                }
                // Cria buffer de áudio e reproduz
                const audioBuffer = audioContext.createBuffer(1, float32.length, 24000);
                audioBuffer.getChannelData(0).set(float32);
                const source = audioContext.createBufferSource();
                source.buffer = audioBuffer;
                source.connect(audioContext.destination);
                source.start();
            }
            let ws = null;
            let sessionId = null;
            let mediaRecorder = null;
            let isRecording = false;
            
            function connect() {
                sessionId = 'test-' + Math.random().toString(36).substr(2, 9);
                ws = new WebSocket(`ws://localhost:8002/ws/${sessionId}`);
                
                ws.onopen = function() {
                    document.getElementById('status').textContent = `Conectado - Sessão: ${sessionId}`;
                    document.getElementById('connectBtn').disabled = true;
                    document.getElementById('disconnectBtn').disabled = false;
                    document.getElementById('messageInput').disabled = false;
                    document.getElementById('sendBtn').disabled = false;
                    document.getElementById('micBtn').disabled = false;
                    addMessage('Sistema', 'Conectado ao Call Center', 'system');
                };
                
                ws.onmessage = function(event) {
                    // Detecta mensagem binária para áudio
                    if (typeof event.data !== 'string') {
                        // Blob contendo áudio PCM
                        event.data.arrayBuffer().then(buffer => playAudioData(buffer));
                        return;
                    }
                    const data = JSON.parse(event.data);
                    let className = 'assistant';
                    
                    if (data.type === 'system') className = 'system';
                    else if (data.type === 'error') className = 'error';
                    else if (data.type === 'transfer') {
                        className = 'system';
                        addMessage('Sistema', `TRANSFERÊNCIA: ${data.message}`, className);
                        return;
                    }
                    
                    addMessage('Assistente', data.message || data.content || JSON.stringify(data), className);
                };
                
                ws.onclose = function() {
                    document.getElementById('status').textContent = 'Desconectado';
                    document.getElementById('connectBtn').disabled = false;
                    document.getElementById('disconnectBtn').disabled = true;
                    document.getElementById('messageInput').disabled = true;
                    document.getElementById('sendBtn').disabled = true;
                    document.getElementById('micBtn').disabled = true;
                    if (isRecording) stopRecording();
                    addMessage('Sistema', 'Conexão encerrada', 'system');
                };
                
                ws.onerror = function(error) {
                    addMessage('Erro', 'Erro na conexão WebSocket', 'error');
                };
            }
            
            function disconnect() {
                if (ws) {
                    ws.close();
                }
            }
            
            function sendMessage() {
                const input = document.getElementById('messageInput');
                const message = input.value.trim();
                
                if (message && ws && ws.readyState === WebSocket.OPEN) {
                    const data = {
                        type: 'text',
                        content: message
                    };
                    
                    ws.send(JSON.stringify(data));
                    addMessage('Você', message, 'user');
                    input.value = '';
                }
            }
            
            function addMessage(sender, message, className) {
                const messagesDiv = document.getElementById('messages');
                const messageDiv = document.createElement('div');
                messageDiv.className = `message ${className}`;
                messageDiv.innerHTML = `<strong>${sender}:</strong> ${message}`;
                messagesDiv.appendChild(messageDiv);
                messagesDiv.scrollTop = messagesDiv.scrollHeight;
            }
            
            // Função para alternar microfone
            async function toggleMic() {
                if (!isRecording) {
                    await startRecording();
                } else {
                    stopRecording();
                }
            }

            // Inicia gravação do microfone
            async function startRecording() {
                try {
                    const stream = await navigator.mediaDevices.getUserMedia({
                        audio: {
                            sampleRate: 24000,
                            channelCount: 1,
                            echoCancellation: true,
                            noiseSuppression: true
                        }
                    });

                    mediaRecorder = new MediaRecorder(stream, {
                        mimeType: 'audio/webm;codecs=opus'
                    });

                    const audioChunks = [];

                    mediaRecorder.ondataavailable = event => {
                        audioChunks.push(event.data);
                    };

                    mediaRecorder.onstop = async () => {
                        const audioBlob = new Blob(audioChunks, { type: 'audio/webm' });
                        const audioBuffer = await audioBlob.arrayBuffer();

                        // Envia áudio via WebSocket
                        if (ws && ws.readyState === WebSocket.OPEN) {
                            ws.send(audioBuffer);
                            addMessage('Você', '🎤 Áudio enviado', 'user');
                        }
                    };

                    mediaRecorder.start();
                    isRecording = true;

                    // Atualiza UI
                    document.getElementById('micBtn').style.backgroundColor = '#4CAF50';
                    document.getElementById('micStatus').textContent = 'Microfone: ON (gravando...)';
                    addMessage('Sistema', '🎤 Gravação iniciada', 'system');

                } catch (error) {
                    console.error('Erro ao acessar microfone:', error);
                    addMessage('Erro', 'Não foi possível acessar o microfone. Verifique as permissões.', 'error');
                }
            }

            // Para gravação do microfone
            function stopRecording() {
                if (mediaRecorder && isRecording) {
                    mediaRecorder.stop();
                    mediaRecorder.stream.getTracks().forEach(track => track.stop());
                    isRecording = false;

                    // Atualiza UI
                    document.getElementById('micBtn').style.backgroundColor = '#f44336';
                    document.getElementById('micStatus').textContent = 'Microfone: OFF';
                    addMessage('Sistema', '🎤 Gravação finalizada', 'system');
                }
            }

            // Enter para enviar
            document.getElementById('messageInput').addEventListener('keypress', function(e) {
                if (e.key === 'Enter') {
                    sendMessage();
                }
            });
        </script>
    </body>
    </html>
    """
    return HTMLResponse(content=html_content)

if __name__ == "__main__":
    # Configuração do Uvicorn
    uvicorn_config = {
        "host": settings.host,
        "port": settings.port,
        "reload": settings.debug,
        "log_level": "info" if not settings.debug else "debug"
    }
    
    logger.info(f"🚀 Iniciando servidor em {settings.host}:{settings.port}")
    
    uvicorn.run("main:app", **uvicorn_config)