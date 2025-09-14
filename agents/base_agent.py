from abc import ABC, abstractmethod
from typing import Dict, Any, Optional, List, Callable
from pydantic import BaseModel
from enum import Enum
from dataclasses import dataclass
from loguru import logger
import json

class AgentRole(str, Enum):
    """Definição dos papéis dos agentes"""
    MANAGER = "manager"
    CLASSIFIER = "classifier"
    CPF_SPECIALIST = "cpf_specialist"
    TICKET_SPECIALIST = "ticket_specialist"
    CUSTOMER_SERVICE = "customer_service"
    TECHNICAL_SUPPORT = "technical_support"
    BILLING_SUPPORT = "billing_support"

class HandoffReason(str, Enum):
    """Razões para transferência entre agentes"""
    SPECIALIZED_KNOWLEDGE = "specialized_knowledge"
    ESCALATION = "escalation"
    COMPLETION = "completion"
    ERROR = "error"
    CLIENT_REQUEST = "client_request"

@dataclass
class AgentContext:
    """Contexto compartilhado entre agentes"""
    session_id: str
    client_cpf: Optional[str] = None
    client_data: Optional[Dict[str, Any]] = None
    conversation_history: List[Dict[str, Any]] = None
    current_problem: Optional[Dict[str, Any]] = None
    active_tickets: List[str] = None
    metadata: Dict[str, Any] = None

    def __post_init__(self):
        if self.conversation_history is None:
            self.conversation_history = []
        if self.active_tickets is None:
            self.active_tickets = []
        if self.metadata is None:
            self.metadata = {}

class AgentResponse(BaseModel):
    """Resposta padronizada dos agentes"""
    success: bool
    message: str
    data: Optional[Dict[str, Any]] = None
    handoff_to: Optional[AgentRole] = None
    handoff_reason: Optional[HandoffReason] = None
    context_updates: Optional[Dict[str, Any]] = None
    suggested_actions: Optional[List[str]] = None

class BaseAgent(ABC):
    """Classe base para todos os agentes"""

    def __init__(self, name: str, role: AgentRole, instructions: str, model: str = "gpt-4"):
        self.name = name
        self.role = role
        self.instructions = instructions
        self.model = model
        self.tools: List[Callable] = []
        self.guardrails: List[Callable] = []

    @abstractmethod
    async def process_message(self, message: str, context: AgentContext) -> AgentResponse:
        """Processa uma mensagem do usuário"""
        pass

    def add_tool(self, tool: Callable):
        """Adiciona uma ferramenta ao agente"""
        self.tools.append(tool)
        logger.info(f"Tool {tool.__name__} adicionada ao agente {self.name}")

    def add_guardrail(self, guardrail: Callable):
        """Adiciona uma proteção ao agente"""
        self.guardrails.append(guardrail)
        logger.info(f"Guardrail {guardrail.__name__} adicionada ao agente {self.name}")

    async def validate_input(self, message: str, context: AgentContext) -> bool:
        """Valida entrada usando guardrails"""
        for guardrail in self.guardrails:
            try:
                if not await guardrail(message, context):
                    logger.warning(f"Guardrail {guardrail.__name__} falhou para {self.name}")
                    return False
            except Exception as e:
                logger.error(f"Erro no guardrail {guardrail.__name__}: {e}")
                return False
        return True

    def update_context(self, context: AgentContext, updates: Dict[str, Any]):
        """Atualiza o contexto com novas informações"""
        for key, value in updates.items():
            if hasattr(context, key):
                setattr(context, key, value)
            else:
                context.metadata[key] = value

        # Adiciona entrada no histórico
        context.conversation_history.append({
            "agent": self.name,
            "role": self.role.value,
            "timestamp": str(context.metadata.get("current_time", "")),
            "updates": updates
        })

    def get_system_prompt(self, context: AgentContext) -> str:
        """Gera prompt do sistema baseado no contexto"""
        base_prompt = f"""
Você é {self.name}, um agente especializado com o papel de {self.role.value}.

INSTRUÇÕES:
{self.instructions}

CONTEXTO DA SESSÃO:
- Session ID: {context.session_id}
- Cliente CPF: {context.client_cpf or 'Não identificado'}
- Problema atual: {context.current_problem or 'Não definido'}
- Tickets ativos: {len(context.active_tickets)} tickets

HISTÓRICO RECENTE:
{self._format_recent_history(context.conversation_history)}

FERRAMENTAS DISPONÍVEIS:
{', '.join([tool.__name__ for tool in self.tools]) if self.tools else 'Nenhuma'}

Responda sempre de forma profissional, clara e útil. Se precisar transferir para outro agente, indique claramente o motivo.
"""
        return base_prompt

    def _format_recent_history(self, history: List[Dict[str, Any]], limit: int = 5) -> str:
        """Formata histórico recente para o prompt"""
        if not history:
            return "Nenhum histórico disponível"

        recent = history[-limit:]
        formatted = []

        for entry in recent:
            formatted.append(f"- {entry.get('agent', 'Unknown')}: {entry.get('updates', {})}")

        return "\n".join(formatted)

    def should_handoff(self, message: str, context: AgentContext) -> Optional[tuple[AgentRole, HandoffReason]]:
        """Determina se deve transferir para outro agente"""
        # Implementação base - pode ser sobrescrita
        return None

    async def cleanup(self):
        """Limpeza de recursos do agente"""
        logger.info(f"Limpando recursos do agente {self.name}")