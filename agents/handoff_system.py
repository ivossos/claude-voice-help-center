from typing import Dict, Any, Optional, List, Callable
from dataclasses import dataclass
from enum import Enum
import asyncio
from datetime import datetime
from loguru import logger

from .base_agent import BaseAgent, AgentRole, AgentContext, AgentResponse, HandoffReason

@dataclass
class HandoffRequest:
    """Solicitação de transferência entre agentes"""
    from_agent: AgentRole
    to_agent: AgentRole
    session_id: str
    reason: HandoffReason
    context: AgentContext
    message: str
    metadata: Optional[Dict[str, Any]] = None
    timestamp: str = None

    def __post_init__(self):
        if self.timestamp is None:
            self.timestamp = datetime.now().isoformat()

@dataclass
class HandoffResponse:
    """Resposta de uma transferência"""
    success: bool
    message: str
    new_agent: Optional[AgentRole] = None
    context_updates: Optional[Dict[str, Any]] = None
    error: Optional[str] = None

class HandoffSystem:
    """
    Sistema de transferências (handoffs) entre agentes
    Inspirado nos padrões dos OpenAI Agents
    """

    def __init__(self):
        self.agents: Dict[AgentRole, BaseAgent] = {}
        self.handoff_rules: Dict[AgentRole, List[AgentRole]] = {}
        self.handoff_callbacks: List[Callable] = []
        self.handoff_history: Dict[str, List[HandoffRequest]] = {}

    def register_agent(self, agent: BaseAgent):
        """Registra um agente no sistema"""
        self.agents[agent.role] = agent
        logger.info(f"Agente {agent.name} ({agent.role.value}) registrado no sistema de handoffs")

    def configure_handoff_rules(self, rules: Dict[AgentRole, List[AgentRole]]):
        """
        Configura regras de transferência entre agentes

        Exemplo:
        {
            AgentRole.MANAGER: [AgentRole.CPF_SPECIALIST, AgentRole.TICKET_SPECIALIST],
            AgentRole.CPF_SPECIALIST: [AgentRole.MANAGER, AgentRole.CUSTOMER_SERVICE],
        }
        """
        self.handoff_rules = rules
        logger.info(f"Regras de handoff configuradas para {len(rules)} agentes")

    def add_handoff_callback(self, callback: Callable):
        """Adiciona callback para ser executado durante handoffs"""
        self.handoff_callbacks.append(callback)

    async def request_handoff(self, request: HandoffRequest) -> HandoffResponse:
        """Processa solicitação de transferência"""
        try:
            logger.info(f"Handoff solicitado: {request.from_agent.value} -> {request.to_agent.value} (Sessão: {request.session_id})")

            # Valida se a transferência é permitida
            if not self._is_handoff_allowed(request.from_agent, request.to_agent):
                return HandoffResponse(
                    success=False,
                    message=f"Transferência de {request.from_agent.value} para {request.to_agent.value} não é permitida",
                    error="handoff_not_allowed"
                )

            # Valida se o agente de destino existe
            if request.to_agent not in self.agents:
                return HandoffResponse(
                    success=False,
                    message=f"Agente {request.to_agent.value} não está disponível",
                    error="agent_not_available"
                )

            # Registra handoff no histórico
            self._record_handoff(request)

            # Executa callbacks de handoff
            await self._execute_handoff_callbacks(request)

            # Atualiza contexto com informações do handoff
            handoff_context_updates = {
                "current_agent": request.to_agent.value,
                "last_handoff": {
                    "from": request.from_agent.value,
                    "to": request.to_agent.value,
                    "reason": request.reason.value,
                    "timestamp": request.timestamp
                }
            }

            # Processa mensagem com o novo agente
            target_agent = self.agents[request.to_agent]

            # Atualiza contexto antes de processar
            for key, value in handoff_context_updates.items():
                if hasattr(request.context, key):
                    setattr(request.context, key, value)
                else:
                    request.context.metadata[key] = value

            # Gera mensagem de introdução baseada no motivo do handoff
            intro_message = self._generate_handoff_intro_message(request)

            # Processa mensagem com o novo agente
            agent_response = await target_agent.process_message(
                f"{intro_message}\n\nMensagem do cliente: {request.message}",
                request.context
            )

            if agent_response.success:
                return HandoffResponse(
                    success=True,
                    message=agent_response.message,
                    new_agent=request.to_agent,
                    context_updates=handoff_context_updates
                )
            else:
                # Se o novo agente falhar, pode fazer fallback
                return await self._handle_handoff_failure(request, agent_response)

        except Exception as e:
            logger.error(f"Erro durante handoff: {e}")
            return HandoffResponse(
                success=False,
                message="Erro interno durante transferência",
                error=str(e)
            )

    async def auto_handoff(self, current_agent: AgentRole, message: str, context: AgentContext) -> Optional[HandoffRequest]:
        """
        Detecta automaticamente se um handoff é necessário
        """
        try:
            if current_agent not in self.agents:
                return None

            agent = self.agents[current_agent]

            # Verifica se o agente atual sugere handoff
            handoff_suggestion = agent.should_handoff(message, context)

            if handoff_suggestion:
                target_agent, reason = handoff_suggestion

                return HandoffRequest(
                    from_agent=current_agent,
                    to_agent=target_agent,
                    session_id=context.session_id,
                    reason=reason,
                    context=context,
                    message=message,
                    metadata={"auto_detected": True}
                )

            return None

        except Exception as e:
            logger.error(f"Erro na detecção automática de handoff: {e}")
            return None

    def _is_handoff_allowed(self, from_agent: AgentRole, to_agent: AgentRole) -> bool:
        """Verifica se a transferência é permitida pelas regras"""
        if from_agent not in self.handoff_rules:
            # Se não há regras específicas, permite qualquer transferência
            return True

        return to_agent in self.handoff_rules[from_agent]

    def _record_handoff(self, request: HandoffRequest):
        """Registra handoff no histórico"""
        session_id = request.session_id

        if session_id not in self.handoff_history:
            self.handoff_history[session_id] = []

        self.handoff_history[session_id].append(request)

    async def _execute_handoff_callbacks(self, request: HandoffRequest):
        """Executa callbacks registrados"""
        for callback in self.handoff_callbacks:
            try:
                await callback(request)
            except Exception as e:
                logger.error(f"Erro no callback de handoff: {e}")

    def _generate_handoff_intro_message(self, request: HandoffRequest) -> str:
        """Gera mensagem de introdução para o novo agente"""
        reason_messages = {
            HandoffReason.SPECIALIZED_KNOWLEDGE: "Você foi acionado devido à necessidade de conhecimento especializado.",
            HandoffReason.ESCALATION: "Esta conversa foi escalada para você devido à complexidade ou urgência.",
            HandoffReason.COMPLETION: "O agente anterior completou sua parte e está transferindo para você.",
            HandoffReason.ERROR: "Houve um problema com o agente anterior, assumindo o atendimento.",
            HandoffReason.CLIENT_REQUEST: "O cliente solicitou transferência para você."
        }

        intro = reason_messages.get(request.reason, "Você está assumindo este atendimento.")

        context_info = []
        if request.context.client_cpf:
            context_info.append(f"Cliente CPF: {request.context.client_cpf}")
        if request.context.current_problem:
            context_info.append(f"Problema: {request.context.current_problem.get('type', 'N/A')}")
        if request.context.active_tickets:
            context_info.append(f"Tickets ativos: {len(request.context.active_tickets)}")

        context_summary = " | ".join(context_info) if context_info else "Nenhum contexto específico"

        return f"{intro}\n\nContexto: {context_summary}\nAgente anterior: {request.from_agent.value}"

    async def _handle_handoff_failure(self, request: HandoffRequest, failed_response: AgentResponse) -> HandoffResponse:
        """Lida com falha no handoff"""
        # Tenta fazer fallback para customer service
        fallback_agent = AgentRole.CUSTOMER_SERVICE

        if fallback_agent in self.agents and fallback_agent != request.to_agent:
            logger.warning(f"Handoff para {request.to_agent.value} falhou, fazendo fallback para {fallback_agent.value}")

            fallback_request = HandoffRequest(
                from_agent=request.from_agent,
                to_agent=fallback_agent,
                session_id=request.session_id,
                reason=HandoffReason.ERROR,
                context=request.context,
                message=request.message,
                metadata={"fallback": True, "original_target": request.to_agent.value}
            )

            return await self.request_handoff(fallback_request)

        return HandoffResponse(
            success=False,
            message="Não foi possível transferir o atendimento. Um supervisor será notificado.",
            error="handoff_failed"
        )

    def get_handoff_history(self, session_id: str) -> List[HandoffRequest]:
        """Retorna histórico de handoffs para uma sessão"""
        return self.handoff_history.get(session_id, [])

    def get_handoff_stats(self) -> Dict[str, Any]:
        """Retorna estatísticas de handoffs"""
        total_handoffs = sum(len(history) for history in self.handoff_history.values())

        reason_counts = {}
        agent_pair_counts = {}

        for history in self.handoff_history.values():
            for handoff in history:
                # Conta por razão
                reason = handoff.reason.value
                reason_counts[reason] = reason_counts.get(reason, 0) + 1

                # Conta por par de agentes
                pair = f"{handoff.from_agent.value} -> {handoff.to_agent.value}"
                agent_pair_counts[pair] = agent_pair_counts.get(pair, 0) + 1

        return {
            "total_handoffs": total_handoffs,
            "active_sessions": len(self.handoff_history),
            "reason_distribution": reason_counts,
            "agent_pair_distribution": agent_pair_counts,
            "registered_agents": [role.value for role in self.agents.keys()]
        }

    async def cleanup_session_history(self, session_id: str):
        """Remove histórico de handoffs de uma sessão"""
        if session_id in self.handoff_history:
            del self.handoff_history[session_id]
            logger.info(f"Histórico de handoffs removido para sessão {session_id}")

    async def shutdown(self):
        """Finaliza sistema de handoffs"""
        for agent in self.agents.values():
            try:
                await agent.cleanup()
            except Exception as e:
                logger.error(f"Erro na limpeza do agente {agent.name}: {e}")

        self.agents.clear()
        self.handoff_history.clear()
        logger.info("Sistema de handoffs finalizado")

# Instância global do sistema de handoffs
handoff_system = HandoffSystem()