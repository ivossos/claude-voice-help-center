import asyncio
import json
import websockets
from typing import Dict, Any, Optional, Callable
from loguru import logger
import base64
import numpy as np

from config import settings
from enhanced_orchestrator import EnhancedOrchestrator as AgentOrchestrator

class RealtimeHandler:
    def __init__(self, session_id: str):
        self.session_id = session_id
        self.ws: Optional[websockets.WebSocketServerProtocol] = None
        self.openai_ws: Optional[websockets.WebSocketClientProtocol] = None
        self.orchestrator = AgentOrchestrator()
        self.conversation_active = True
        self.audio_buffer = []
        
    async def connect_to_openai(self):
        """
        Conecta com a API Real Time da OpenAI
        """
        headers = {
            "Authorization": f"Bearer {settings.openai_api_key}",
            "OpenAI-Beta": "realtime=v1"
        }
        
        try:
            self.openai_ws = await websockets.connect(
                f"{settings.realtime_ws_url}?model={settings.openai_model}",
                extra_headers=headers
            )
            
            # Configura sessão
            await self._configure_session()
            
            logger.info(f"Conectado à OpenAI Real Time API - Sessão: {self.session_id}")
            
        except Exception as e:
            logger.error(f"Erro ao conectar com OpenAI: {e}")
            raise
    
    async def _configure_session(self):
        """
        Configura a sessão da OpenAI Real Time API
        """
        session_config = {
            "type": "session.update",
            "session": {
                "modalities": ["text", "audio"],
                "instructions": self._get_system_instructions(),
                "voice": settings.voice,
                "input_audio_format": "pcm16",
                "output_audio_format": "pcm16",
                "input_audio_transcription": {
                    "model": "whisper-1"
                },
                "turn_detection": {
                    "type": "server_vad",
                    "threshold": 0.5,
                    "prefix_padding_ms": 300,
                    "silence_duration_ms": 200
                },
                "tools": [
                    {
                        "type": "function",
                        "name": "process_customer_request",
                        "description": "Processa solicitação do cliente usando os agents especializados",
                        "parameters": {
                            "type": "object",
                            "properties": {
                                "user_input": {
                                    "type": "string",
                                    "description": "O que o cliente disse"
                                },
                                "transcript": {
                                    "type": "string", 
                                    "description": "Transcrição do áudio"
                                }
                            },
                            "required": ["user_input"]
                        }
                    },
                    {
                        "type": "function",
                        "name": "transfer_to_human",
                        "description": "Transfere atendimento para humano",
                        "parameters": {
                            "type": "object",
                            "properties": {
                                "reason": {
                                    "type": "string",
                                    "description": "Motivo da transferência"
                                }
                            },
                            "required": ["reason"]
                        }
                    }
                ]
            }
        }
        
        await self.openai_ws.send(json.dumps(session_config))
    
    def _get_system_instructions(self) -> str:
        """
        Retorna instruções do sistema para a IA
        """
        return """
        Você é um assistente virtual para call center especializado em atendimento ao cliente.

        PERSONALIDADE:
        - Seja sempre educado, empático e profissional
        - Fale de forma natural e conversacional 
        - Use linguagem brasileira e seja cordial
        - Mantenha tom positivo mesmo com problemas
        
        FLUXO DE ATENDIMENTO:
        1. Cumprimente o cliente de forma calorosa
        2. Identifique o problema ou necessidade
        3. Use a função process_customer_request para processar via agents especializados
        4. Forneça soluções claras e práticas
        5. Se necessário, use transfer_to_human
        
        DIRETRIZES:
        - SEMPRE use as funções disponíveis para processar solicitações
        - NÃO invente informações sobre contas, saldos ou dados pessoais
        - Se não souber algo, seja honesto e busque ajuda dos agents
        - Para problemas complexos ou solicitações de cancelamento, transfira para humano
        - Mantenha conversas focadas no problema do cliente
        
        EXEMPLOS DE RESPOSTA:
        - "Olá! Bem-vindo ao nosso atendimento. Como posso ajudá-lo hoje?"
        - "Entendi seu problema. Deixe-me verificar isso para você."
        - "Vou conectar você com nossa equipe especializada que pode resolver isso melhor."
        
        Lembre-se: Você é a primeira linha de atendimento. Seja eficiente mas humano.
        """
    
    async def handle_client_connection(self, websocket: websockets.WebSocketServerProtocol):
        """
        Gerencia conexão com cliente
        """
        self.ws = websocket
        logger.info(f"Cliente conectado - Sessão: {self.session_id}")
        
        try:
            # Conecta com OpenAI
            await self.connect_to_openai()
            
            # Inicia loops de processamento em paralelo
            client_task = asyncio.create_task(self._handle_client_messages())
            openai_task = asyncio.create_task(self._handle_openai_messages())
            
            # Aguarda até uma das tasks finalizar
            done, pending = await asyncio.wait(
                [client_task, openai_task],
                return_when=asyncio.FIRST_COMPLETED
            )
            
            # Cancela tasks pendentes
            for task in pending:
                task.cancel()
                
        except Exception as e:
            logger.error(f"Erro na conexão: {e}")
        finally:
            await self._cleanup()
    
    async def _handle_client_messages(self):
        """
        Processa mensagens do cliente
        """
        try:
            while True:
                try:
                    # Método correto para FastAPI WebSocket
                    message = await self.ws.receive_text()
                    logger.info(f"Mensagem recebida do cliente: {message}")

                    # Parse do JSON
                    data = json.loads(message)
                    await self._handle_client_text_message(data)

                except websockets.exceptions.ConnectionClosed:
                    logger.info("Cliente desconectou")
                    break
                except json.JSONDecodeError as e:
                    logger.error(f"Erro decodificando JSON: {e}")
                except Exception as msg_error:
                    logger.error(f"Erro processando mensagem individual: {msg_error}")
                    # Não quebra o loop em erros individuais
                    continue

        except Exception as e:
            logger.error(f"Erro processando mensagem do cliente: {e}")
    
    async def _handle_openai_messages(self):
        """
        Processa mensagens da OpenAI
        """
        try:
            async for message in self.openai_ws:
                data = json.loads(message)
                await self._handle_openai_message(data)
                
        except websockets.exceptions.ConnectionClosed:
            logger.info("Conexão com OpenAI encerrada")
        except Exception as e:
            logger.error(f"Erro processando mensagem da OpenAI: {e}")
    
    async def _handle_client_text_message(self, data: Dict[str, Any]):
        """
        Processa mensagem de texto do cliente
        """
        if data.get("type") == "text":
            # Envia texto para OpenAI
            text_event = {
                "type": "conversation.item.create",
                "item": {
                    "type": "message",
                    "role": "user",
                    "content": [
                        {
                            "type": "input_text",
                            "text": data.get("content", "")
                        }
                    ]
                }
            }
            
            await self.openai_ws.send(json.dumps(text_event))
            
            # Solicita resposta
            await self.openai_ws.send(json.dumps({"type": "response.create"}))
    
    async def _send_audio_to_openai(self, audio_data: bytes):
        """
        Envia áudio para OpenAI
        """
        # Converte para base64
        audio_b64 = base64.b64encode(audio_data).decode()
        
        audio_event = {
            "type": "input_audio_buffer.append",
            "audio": audio_b64
        }
        
        await self.openai_ws.send(json.dumps(audio_event))
    
    async def _handle_openai_message(self, data: Dict[str, Any]):
        """
        Processa mensagens da OpenAI
        """
        event_type = data.get("type")
        
        if event_type == "session.created":
            logger.info("Sessão OpenAI criada")
            
        elif event_type == "input_audio_buffer.speech_started":
            logger.debug("Cliente começou a falar")
            
        elif event_type == "input_audio_buffer.speech_stopped":
            logger.debug("Cliente parou de falar")
            
        elif event_type == "conversation.item.input_audio_transcription.completed":
            # Transcrição do áudio
            transcript = data.get("transcript", "")
            logger.info(f"Transcrição: {transcript}")
            
        elif event_type == "response.audio.delta":
            # Áudio de resposta da IA
            if "delta" in data:
                audio_data = base64.b64decode(data["delta"])
                await self._send_audio_to_client(audio_data)
                
        elif event_type == "response.text.delta":
            # Texto de resposta da IA
            if "delta" in data:
                await self._send_text_to_client(data["delta"])
                
        elif event_type == "response.function_call_delta":
            # Chamada de função
            await self._handle_function_call(data)
            
        elif event_type == "error":
            logger.error(f"Erro da OpenAI: {data}")
    
    async def _handle_function_call(self, data: Dict[str, Any]):
        """
        Processa chamada de função
        """
        call_id = data.get("call_id")
        name = data.get("name")
        arguments = data.get("arguments", "{}")
        
        try:
            args = json.loads(arguments)
            
            if name == "process_customer_request":
                # Processa via orchestrador
                result = await self.orchestrator.process_conversation(
                    self.session_id,
                    args.get("user_input", ""),
                    args.get("transcript")
                )
                
                # Responde à função
                function_response = {
                    "type": "conversation.item.create",
                    "item": {
                        "type": "function_call_output",
                        "call_id": call_id,
                        "output": json.dumps({
                            "success": result.success,
                            "message": result.message,
                            "data": result.data,
                            "requires_human": result.requires_human_transfer
                        })
                    }
                }
                
                await self.openai_ws.send(json.dumps(function_response))
                
                # Se precisa transferir, finaliza conversa
                if result.requires_human_transfer:
                    await self._initiate_human_transfer(result.message)
                    
            elif name == "transfer_to_human":
                await self._initiate_human_transfer(args.get("reason", "Solicitação do cliente"))
                
        except Exception as e:
            logger.error(f"Erro processando função {name}: {e}")
    
    async def _send_audio_to_client(self, audio_data: bytes):
        """
        Envia áudio para cliente
        """
        # Send raw audio bytes to the FastAPI WebSocket client
        if self.ws:
            try:
                # FastAPI WebSocket supports send_bytes for binary data
                await self.ws.send_bytes(audio_data)
                logger.debug("Áudio enviado para cliente")
            except Exception as e:
                logger.error(f"Erro enviando áudio: {e}")
    
    async def _send_text_to_client(self, text: str):
        """
        Envia texto para cliente
        """
        if self.ws:
            try:
                message = {
                    "type": "text",
                    "content": text,
                    "timestamp": asyncio.get_event_loop().time()
                }
                await self.ws.send_text(json.dumps(message))
                logger.info(f"Texto enviado para cliente: {text}")
            except Exception as e:
                logger.error(f"Erro enviando texto: {e}")
    
    async def _initiate_human_transfer(self, reason: str):
        """
        Inicia processo de transferência para humano
        """
        logger.info(f"Transferindo para humano - Sessão {self.session_id}: {reason}")
        
        # Obtém resumo da sessão
        summary = await self.orchestrator.get_session_summary(self.session_id)
        
        # Notifica cliente
        transfer_message = {
            "type": "transfer",
            "message": "Transferindo para atendente humano. Aguarde um momento...",
            "reason": reason,
            "session_summary": summary
        }
        
        if self.ws:
            await self.ws.send_text(json.dumps(transfer_message))
        
        # Finaliza conversa automatizada
        self.conversation_active = False
    
    async def _cleanup(self):
        """
        Limpa recursos da sessão
        """
        logger.info(f"Limpando sessão {self.session_id}")
        
        # Fecha conexão com OpenAI
        if self.openai_ws and not self.openai_ws.closed:
            await self.openai_ws.close()
        
        # Fecha conexão com cliente
        if self.ws:
            try:
                await self.ws.close()
            except RuntimeError as e:
                if "close message has been sent" not in str(e):
                    logger.error(f"Erro fechando websocket: {e}")
        
        # Limpa sessão no orchestrador
        await self.orchestrator.cleanup_session(self.session_id)
        await self.orchestrator.close()
    
    async def send_system_message(self, message: str):
        """
        Envia mensagem do sistema para o cliente
        """
        if self.ws:
            system_msg = {
                "type": "system",
                "message": message,
                "timestamp": asyncio.get_event_loop().time()
            }
            await self.ws.send_text(json.dumps(system_msg))