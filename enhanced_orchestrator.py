from typing import Dict, List, Optional, Any
import asyncio
from loguru import logger

from agents.base_agent import AgentRole, AgentContext
from agents.manager_agent import ManagerAgent
from agents.specialized_agents import TechnicalSupportAgent, BillingSupportAgent, CustomerServiceAgent
from agents.context_manager import context_manager
from agents.handoff_system import handoff_system, HandoffRequest
from config import settings

class EnhancedOrchestrator:
    """
    Orquestrador melhorado baseado nos padrões OpenAI Agents
    Implementa Manager pattern, Context Injection e Handoffs
    """

    def __init__(self):
        self.current_agent = AgentRole.MANAGER
        self.session_contexts: Dict[str, AgentContext] = {}

        # Inicializa agentes
        self.manager = ManagerAgent()
        self.technical_support = TechnicalSupportAgent()
        self.billing_support = BillingSupportAgent()
        self.customer_service = CustomerServiceAgent()

        # Configura sistema de handoffs
        self._setup_handoff_system()

        logger.info("Enhanced Orchestrator inicializado com padrões OpenAI Agents")

    def _setup_handoff_system(self):
        """Configura sistema de handoffs entre agentes"""

        # Registra agentes no sistema de handoff
        handoff_system.register_agent(self.manager)
        handoff_system.register_agent(self.technical_support)
        handoff_system.register_agent(self.billing_support)
        handoff_system.register_agent(self.customer_service)

        # Configura regras de transferência
        handoff_rules = {
            AgentRole.MANAGER: [
                AgentRole.TECHNICAL_SUPPORT,
                AgentRole.BILLING_SUPPORT,
                AgentRole.CUSTOMER_SERVICE
            ],
            AgentRole.TECHNICAL_SUPPORT: [
                AgentRole.MANAGER,
                AgentRole.CUSTOMER_SERVICE
            ],
            AgentRole.BILLING_SUPPORT: [
                AgentRole.MANAGER,
                AgentRole.CUSTOMER_SERVICE
            ],
            AgentRole.CUSTOMER_SERVICE: [
                AgentRole.MANAGER,
                AgentRole.TECHNICAL_SUPPORT,
                AgentRole.BILLING_SUPPORT
            ]
        }

        handoff_system.configure_handoff_rules(handoff_rules)

        # Adiciona callback para logging de handoffs
        handoff_system.add_handoff_callback(self._log_handoff)

    async def _log_handoff(self, request: HandoffRequest):
        """Callback para logging de handoffs"""
        logger.info(
            f"HANDOFF: {request.from_agent.value} -> {request.to_agent.value} "
            f"| Sessão: {request.session_id} | Motivo: {request.reason.value}"
        )

    async def process_message(self, session_id: str, message: str) -> Dict[str, Any]:
        """
        Processa mensagem usando o padrão Manager com handoffs automáticos
        """
        try:
            # Obtém ou cria contexto da sessão
            context = await context_manager.get_or_create_context(session_id)

            # Adiciona mensagem ao histórico
            await context_manager.add_conversation_entry(
                session_id, "user", message
            )

            # Determina agente atual (padrão: Manager)
            current_agent_role = context.metadata.get("current_agent", AgentRole.MANAGER.value)
            current_agent_role = AgentRole(current_agent_role)

            # Verifica se handoff automático é necessário
            auto_handoff = await handoff_system.auto_handoff(current_agent_role, message, context)

            if auto_handoff:
                logger.info(f"Handoff automático detectado para sessão {session_id}")
                handoff_response = await handoff_system.request_handoff(auto_handoff)

                if handoff_response.success:
                    # Atualiza contexto com novo agente
                    await context_manager.update_context(session_id, {
                        "current_agent": handoff_response.new_agent.value
                    })
                    current_agent_role = handoff_response.new_agent

                    return {
                        "success": True,
                        "message": handoff_response.message,
                        "agent": handoff_response.new_agent.value,
                        "handoff_performed": True,
                        "context_summary": await context_manager.get_context_summary(session_id)
                    }

            # Processa mensagem com agente atual
            agent = self._get_agent_by_role(current_agent_role)
            if not agent:
                # Fallback para manager
                agent = self.manager
                current_agent_role = AgentRole.MANAGER

            agent_response = await agent.process_message(message, context)

            # Verifica se resposta sugere handoff
            if agent_response.handoff_to:
                handoff_request = HandoffRequest(
                    from_agent=current_agent_role,
                    to_agent=agent_response.handoff_to,
                    session_id=session_id,
                    reason=agent_response.handoff_reason,
                    context=context,
                    message=message,
                    metadata={"suggested_by_agent": True}
                )

                handoff_response = await handoff_system.request_handoff(handoff_request)

                if handoff_response.success:
                    # Atualiza contexto
                    if handoff_response.context_updates:
                        await context_manager.update_context(session_id, handoff_response.context_updates)

                    return {
                        "success": True,
                        "message": handoff_response.message,
                        "agent": handoff_response.new_agent.value,
                        "handoff_performed": True,
                        "handoff_reason": agent_response.handoff_reason.value,
                        "context_summary": await context_manager.get_context_summary(session_id)
                    }

            # Atualiza contexto com resposta do agente
            if agent_response.context_updates:
                await context_manager.update_context(session_id, agent_response.context_updates)

            # Adiciona resposta ao histórico
            await context_manager.add_conversation_entry(
                session_id, "assistant", agent_response.message,
                {"agent": agent.name, "role": agent.role.value}
            )

            return {
                "success": agent_response.success,
                "message": agent_response.message,
                "agent": agent.name,
                "agent_role": agent.role.value,
                "data": agent_response.data,
                "suggested_actions": agent_response.suggested_actions,
                "context_summary": await context_manager.get_context_summary(session_id)
            }

        except Exception as e:
            logger.error(f"Erro no enhanced orchestrator: {e}")

            # Fallback para customer service em caso de erro
            try:
                context = await context_manager.get_or_create_context(session_id)
                fallback_response = await self.customer_service.process_message(
                    f"Houve um erro interno. Mensagem original: {message}",
                    context
                )

                return {
                    "success": False,
                    "message": fallback_response.message,
                    "agent": self.customer_service.name,
                    "error": "internal_error",
                    "fallback_used": True
                }

            except Exception as fallback_error:
                logger.error(f"Erro no fallback: {fallback_error}")
                return {
                    "success": False,
                    "message": "Desculpe, ocorreu um erro interno. Um supervisor humano será notificado.",
                    "error": "critical_error",
                    "requires_human_intervention": True
                }

    def _get_agent_by_role(self, role: AgentRole):
        """Retorna agente baseado no role"""
        role_mapping = {
            AgentRole.MANAGER: self.manager,
            AgentRole.TECHNICAL_SUPPORT: self.technical_support,
            AgentRole.BILLING_SUPPORT: self.billing_support,
            AgentRole.CUSTOMER_SERVICE: self.customer_service
        }
        return role_mapping.get(role)

    async def get_session_status(self, session_id: str) -> Dict[str, Any]:
        """Retorna status detalhado da sessão"""
        try:
            context_summary = await context_manager.get_context_summary(session_id)
            handoff_history = handoff_system.get_handoff_history(session_id)

            return {
                "session_id": session_id,
                "context": context_summary,
                "handoff_history": [
                    {
                        "from": h.from_agent.value,
                        "to": h.to_agent.value,
                        "reason": h.reason.value,
                        "timestamp": h.timestamp
                    } for h in handoff_history
                ],
                "current_agent": context_summary.get("metadata", {}).get("current_agent", "manager"),
                "active": session_id in context_manager.contexts
            }

        except Exception as e:
            logger.error(f"Erro ao obter status da sessão {session_id}: {e}")
            return {"error": str(e)}

    async def inject_context_data(self, session_id: str, data_type: str, data: Dict[str, Any]) -> bool:
        """Injeta dados estruturados no contexto da sessão"""
        return await context_manager.inject_context_data(session_id, data_type, data)

    async def force_handoff(self, session_id: str, target_agent: AgentRole, reason: str = "manual") -> Dict[str, Any]:
        """Força transferência para agente específico"""
        try:
            context = await context_manager.get_or_create_context(session_id)
            current_agent = AgentRole(context.metadata.get("current_agent", AgentRole.MANAGER.value))

            handoff_request = HandoffRequest(
                from_agent=current_agent,
                to_agent=target_agent,
                session_id=session_id,
                reason=reason,
                context=context,
                message="Transferência manual",
                metadata={"manual": True}
            )

            handoff_response = await handoff_system.request_handoff(handoff_request)

            if handoff_response.success and handoff_response.context_updates:
                await context_manager.update_context(session_id, handoff_response.context_updates)

            return {
                "success": handoff_response.success,
                "message": handoff_response.message,
                "new_agent": handoff_response.new_agent.value if handoff_response.new_agent else None
            }

        except Exception as e:
            logger.error(f"Erro na transferência manual: {e}")
            return {"success": False, "error": str(e)}

    async def get_system_stats(self) -> Dict[str, Any]:
        """Retorna estatísticas do sistema"""
        try:
            session_stats = await context_manager.get_session_stats()
            handoff_stats = handoff_system.get_handoff_stats()

            return {
                "sessions": session_stats,
                "handoffs": handoff_stats,
                "agents": {
                    "manager": {"name": self.manager.name, "role": self.manager.role.value},
                    "technical": {"name": self.technical_support.name, "role": self.technical_support.role.value},
                    "billing": {"name": self.billing_support.name, "role": self.billing_support.role.value},
                    "customer_service": {"name": self.customer_service.name, "role": self.customer_service.role.value}
                },
                "system_health": "operational"
            }

        except Exception as e:
            logger.error(f"Erro ao obter estatísticas: {e}")
            return {"error": str(e), "system_health": "degraded"}

    async def cleanup_session(self, session_id: str):
        """Limpa recursos de uma sessão"""
        try:
            await context_manager.remove_context(session_id)
            await handoff_system.cleanup_session_history(session_id)
            logger.info(f"Sessão {session_id} limpa com sucesso")

        except Exception as e:
            logger.error(f"Erro na limpeza da sessão {session_id}: {e}")

    async def close(self):
        """Finaliza o orquestrador"""
        try:
            # Limpa contextos expirados
            expired_count = await context_manager.cleanup_expired_contexts()
            logger.info(f"Removed {expired_count} expired contexts")

            # Finaliza sistema de handoffs
            await handoff_system.shutdown()

            # Cleanup dos agentes individuais
            await self.manager.cleanup()
            await self.technical_support.cleanup()
            await self.billing_support.cleanup()
            await self.customer_service.cleanup()

            logger.info("Enhanced Orchestrator finalizado")

        except Exception as e:
            logger.error(f"Erro na finalização do orchestrator: {e}")

# Backward compatibility - alias para o orquestrador original
AgentOrchestrator = EnhancedOrchestrator