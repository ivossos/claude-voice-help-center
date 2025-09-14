from typing import Dict, Any, Optional, List
from dataclasses import dataclass, asdict
import json
import asyncio
from datetime import datetime, timedelta
from loguru import logger

from .base_agent import AgentContext

class ContextManager:
    """
    Gerenciador de contexto estruturado inspirado nos OpenAI Agents
    Implementa injeção de contexto e estado compartilhado
    """

    def __init__(self):
        self.contexts: Dict[str, AgentContext] = {}
        self.context_locks: Dict[str, asyncio.Lock] = {}
        self.cleanup_interval = 3600  # 1 hora

    async def get_or_create_context(self, session_id: str) -> AgentContext:
        """Obtém ou cria contexto para uma sessão"""
        if session_id not in self.contexts:
            self.contexts[session_id] = AgentContext(session_id=session_id)
            self.context_locks[session_id] = asyncio.Lock()
            logger.info(f"Novo contexto criado para sessão {session_id}")

        return self.contexts[session_id]

    async def update_context(self, session_id: str, updates: Dict[str, Any]) -> bool:
        """Atualiza contexto de forma thread-safe"""
        try:
            if session_id not in self.contexts:
                await self.get_or_create_context(session_id)

            async with self.context_locks[session_id]:
                context = self.contexts[session_id]

                # Atualiza campos específicos
                for key, value in updates.items():
                    if hasattr(context, key):
                        setattr(context, key, value)
                    else:
                        context.metadata[key] = value

                # Adiciona timestamp da atualização
                context.metadata["last_update"] = datetime.now().isoformat()

                logger.debug(f"Contexto atualizado para sessão {session_id}: {list(updates.keys())}")
                return True

        except Exception as e:
            logger.error(f"Erro ao atualizar contexto {session_id}: {e}")
            return False

    async def inject_context_data(self, session_id: str, data_type: str, data: Dict[str, Any]) -> bool:
        """Injeta dados estruturados no contexto"""
        try:
            context = await self.get_or_create_context(session_id)

            async with self.context_locks[session_id]:
                # Estrutura de dados injetados
                if "injected_data" not in context.metadata:
                    context.metadata["injected_data"] = {}

                context.metadata["injected_data"][data_type] = {
                    "data": data,
                    "timestamp": datetime.now().isoformat(),
                    "source": "context_injection"
                }

                logger.info(f"Dados {data_type} injetados no contexto {session_id}")
                return True

        except Exception as e:
            logger.error(f"Erro ao injetar dados no contexto {session_id}: {e}")
            return False

    async def add_conversation_entry(self, session_id: str, role: str, message: str, metadata: Optional[Dict[str, Any]] = None) -> bool:
        """Adiciona entrada no histórico de conversa"""
        try:
            context = await self.get_or_create_context(session_id)

            entry = {
                "role": role,
                "message": message,
                "timestamp": datetime.now().isoformat(),
                "metadata": metadata or {}
            }

            async with self.context_locks[session_id]:
                context.conversation_history.append(entry)

                # Mantém apenas as últimas 50 mensagens
                if len(context.conversation_history) > 50:
                    context.conversation_history = context.conversation_history[-50:]

                return True

        except Exception as e:
            logger.error(f"Erro ao adicionar entrada na conversa {session_id}: {e}")
            return False

    async def get_context_summary(self, session_id: str) -> Dict[str, Any]:
        """Gera resumo do contexto para injeção em prompts"""
        try:
            if session_id not in self.contexts:
                return {"error": "Contexto não encontrado"}

            context = self.contexts[session_id]

            summary = {
                "session_id": session_id,
                "client_identified": bool(context.client_cpf),
                "client_cpf": context.client_cpf,
                "client_name": context.client_data.get("name") if context.client_data else None,
                "current_problem": context.current_problem,
                "active_tickets": len(context.active_tickets),
                "conversation_length": len(context.conversation_history),
                "last_messages": context.conversation_history[-5:] if context.conversation_history else [],
                "injected_data_types": list(context.metadata.get("injected_data", {}).keys()),
                "session_duration": self._calculate_session_duration(context),
                "metadata_keys": list(context.metadata.keys())
            }

            return summary

        except Exception as e:
            logger.error(f"Erro ao gerar resumo do contexto {session_id}: {e}")
            return {"error": str(e)}

    async def export_context(self, session_id: str) -> Optional[str]:
        """Exporta contexto em formato JSON"""
        try:
            if session_id not in self.contexts:
                return None

            context = self.contexts[session_id]

            # Converte o contexto para dicionário
            context_dict = {
                "session_id": context.session_id,
                "client_cpf": context.client_cpf,
                "client_data": context.client_data,
                "conversation_history": context.conversation_history,
                "current_problem": context.current_problem,
                "active_tickets": context.active_tickets,
                "metadata": context.metadata
            }

            return json.dumps(context_dict, indent=2, ensure_ascii=False)

        except Exception as e:
            logger.error(f"Erro ao exportar contexto {session_id}: {e}")
            return None

    async def import_context(self, session_id: str, context_json: str) -> bool:
        """Importa contexto de JSON"""
        try:
            context_dict = json.loads(context_json)

            # Recria o contexto
            context = AgentContext(
                session_id=context_dict["session_id"],
                client_cpf=context_dict.get("client_cpf"),
                client_data=context_dict.get("client_data"),
                conversation_history=context_dict.get("conversation_history", []),
                current_problem=context_dict.get("current_problem"),
                active_tickets=context_dict.get("active_tickets", []),
                metadata=context_dict.get("metadata", {})
            )

            self.contexts[session_id] = context
            if session_id not in self.context_locks:
                self.context_locks[session_id] = asyncio.Lock()

            logger.info(f"Contexto importado para sessão {session_id}")
            return True

        except Exception as e:
            logger.error(f"Erro ao importar contexto {session_id}: {e}")
            return False

    async def cleanup_expired_contexts(self):
        """Remove contextos expirados"""
        try:
            current_time = datetime.now()
            expired_sessions = []

            for session_id, context in self.contexts.items():
                last_update = context.metadata.get("last_update")
                if last_update:
                    last_update_time = datetime.fromisoformat(last_update)
                    if (current_time - last_update_time).seconds > self.cleanup_interval:
                        expired_sessions.append(session_id)

            # Remove sessões expiradas
            for session_id in expired_sessions:
                await self.remove_context(session_id)
                logger.info(f"Contexto expirado removido: {session_id}")

            return len(expired_sessions)

        except Exception as e:
            logger.error(f"Erro na limpeza de contextos: {e}")
            return 0

    async def remove_context(self, session_id: str) -> bool:
        """Remove contexto específico"""
        try:
            if session_id in self.contexts:
                del self.contexts[session_id]
            if session_id in self.context_locks:
                del self.context_locks[session_id]

            logger.info(f"Contexto removido: {session_id}")
            return True

        except Exception as e:
            logger.error(f"Erro ao remover contexto {session_id}: {e}")
            return False

    def _calculate_session_duration(self, context: AgentContext) -> Optional[str]:
        """Calcula duração da sessão"""
        try:
            if not context.conversation_history:
                return None

            first_message = context.conversation_history[0]["timestamp"]
            last_message = context.conversation_history[-1]["timestamp"]

            start_time = datetime.fromisoformat(first_message)
            end_time = datetime.fromisoformat(last_message)

            duration = end_time - start_time
            return str(duration)

        except Exception:
            return None

    async def get_active_sessions(self) -> List[str]:
        """Retorna lista de sessões ativas"""
        return list(self.contexts.keys())

    async def get_session_stats(self) -> Dict[str, Any]:
        """Retorna estatísticas das sessões"""
        try:
            stats = {
                "total_sessions": len(self.contexts),
                "sessions_with_clients": sum(1 for ctx in self.contexts.values() if ctx.client_cpf),
                "sessions_with_problems": sum(1 for ctx in self.contexts.values() if ctx.current_problem),
                "total_active_tickets": sum(len(ctx.active_tickets) for ctx in self.contexts.values()),
                "total_conversation_entries": sum(len(ctx.conversation_history) for ctx in self.contexts.values())
            }

            return stats

        except Exception as e:
            logger.error(f"Erro ao calcular estatísticas: {e}")
            return {}

# Instância global do gerenciador de contexto
context_manager = ContextManager()