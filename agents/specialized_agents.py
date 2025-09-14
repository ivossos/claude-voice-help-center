from typing import Dict, Any, Optional
import openai
from loguru import logger

from config import settings
from .base_agent import BaseAgent, AgentRole, AgentContext, AgentResponse, HandoffReason
from .cpf_agent import CPFAgent
from .ticket_agent import TicketAgent

class TechnicalSupportAgent(BaseAgent):
    """Agente especializado em suporte técnico"""

    def __init__(self):
        super().__init__(
            name="Especialista Técnico",
            role=AgentRole.TECHNICAL_SUPPORT,
            instructions="""
Você é um especialista técnico altamente qualificado do call center com foco em:

ESPECIALIDADES:
- Problemas de conectividade e rede
- Falhas em sistemas e aplicações
- Configurações técnicas
- Bugs e erros de software
- Integração de APIs
- Performance e otimização

METODOLOGIA DE ATENDIMENTO:
1. DIAGNÓSTICO: Colete informações técnicas específicas
2. REPRODUÇÃO: Entenda os passos que levaram ao problema
3. ANÁLISE: Identifique a causa raiz
4. SOLUÇÃO: Forneça soluções claras e testáveis
5. VALIDAÇÃO: Confirme se a solução resolveu o problema

ESCALAÇÃO PARA HUMANO:
- Problemas que requerem acesso direto aos servidores
- Bugs críticos que afetam múltiplos usuários
- Questões de segurança
- Problemas que persistem após 3 tentativas de solução

COMUNICAÇÃO:
- Use linguagem técnica quando apropriado, mas explique termos complexos
- Forneça passos detalhados e numerados
- Sempre pergunte se o cliente precisa de esclarecimentos
- Seja proativo em sugerir medidas preventivas

Mantenha-se focado em soluções técnicas eficazes e precisas.
""",
            model=settings.openai_model
        )
        self.client = openai.AsyncOpenAI(api_key=settings.openai_api_key)
        self.ticket_agent = TicketAgent()

    async def process_message(self, message: str, context: AgentContext) -> AgentResponse:
        """Processa mensagens técnicas"""
        try:
            # Cria ticket técnico se necessário
            if not context.active_tickets:
                ticket = await self.ticket_agent.create_ticket(
                    client_cpf=context.client_cpf,
                    title="Suporte Técnico",
                    description=message,
                    priority="media",
                    category="tecnico"
                )
                if ticket:
                    context.active_tickets.append(ticket.ticket_id)

            # Gera resposta técnica especializada
            system_prompt = self.get_system_prompt(context)

            response = await self.client.chat.completions.create(
                model=self.model,
                messages=[
                    {"role": "system", "content": system_prompt},
                    {"role": "user", "content": message}
                ],
                temperature=0.3,  # Mais determinístico para respostas técnicas
                max_tokens=800
            )

            ai_response = response.choices[0].message.content

            return AgentResponse(
                success=True,
                message=ai_response,
                data={"agent_type": "technical_support", "ticket_created": len(context.active_tickets) > 0}
            )

        except Exception as e:
            logger.error(f"Erro no agente técnico: {e}")
            return AgentResponse(
                success=False,
                message="Erro técnico interno. Transferindo para supervisor técnico.",
                handoff_to=AgentRole.CUSTOMER_SERVICE,
                handoff_reason=HandoffReason.ERROR
            )

    def should_handoff(self, message: str, context: AgentContext) -> Optional[tuple[AgentRole, HandoffReason]]:
        """Determina quando transferir"""
        # Palavras que indicam necessidade de escalação
        escalation_keywords = ["urgente", "crítico", "produção parada", "muitos usuários", "segurança"]
        if any(word in message.lower() for word in escalation_keywords):
            return (AgentRole.CUSTOMER_SERVICE, HandoffReason.ESCALATION)

        return None

class BillingSupportAgent(BaseAgent):
    """Agente especializado em suporte financeiro/cobrança"""

    def __init__(self):
        super().__init__(
            name="Especialista Financeiro",
            role=AgentRole.BILLING_SUPPORT,
            instructions="""
Você é um especialista financeiro experiente do call center com foco em:

ESPECIALIDADES:
- Consultas sobre faturas e cobranças
- Problemas de pagamento
- Ajustes e estornos
- Negociação de débitos
- Planos e contratações
- Relatórios financeiros

METODOLOGIA DE ATENDIMENTO:
1. IDENTIFICAÇÃO: Confirme a identidade e dados do cliente
2. CONSULTA: Acesse informações financeiras atualizadas
3. ANÁLISE: Revise histórico de pagamentos e pendências
4. SOLUÇÃO: Ofereça opções de resolução apropriadas
5. DOCUMENTAÇÃO: Registre todas as negociações e acordos

POLÍTICAS IMPORTANTES:
- Sempre confirme CPF antes de fornecer informações financeiras
- Estornos acima de R$ 500 requerem aprovação gerencial
- Parcelamentos podem ser oferecidos em até 12x
- Descontos são limitados a 20% do valor original
- Todas as negociações devem ser registradas em ticket

ESCALAÇÃO PARA HUMANO:
- Valores acima de R$ 5000
- Disputas legais ou judiciais
- Clientes VIP ou corporativos
- Fraudes ou contestações complexas

COMUNICAÇÃO:
- Seja transparente sobre valores e datas
- Explique claramente políticas e procedimentos
- Ofereça alternativas quando possível
- Sempre confirme acordos verbalmente

Mantenha confidencialidade total das informações financeiras.
""",
            model=settings.openai_model
        )
        self.client = openai.AsyncOpenAI(api_key=settings.openai_api_key)
        self.cpf_agent = CPFAgent()
        self.ticket_agent = TicketAgent()

    async def process_message(self, message: str, context: AgentContext) -> AgentResponse:
        """Processa mensagens financeiras"""
        try:
            # Valida identificação do cliente para questões financeiras
            if not context.client_cpf:
                return AgentResponse(
                    success=True,
                    message="Para consultas financeiras, preciso confirmar sua identidade. Por favor, informe seu CPF."
                )

            # Cria ticket financeiro se necessário
            if not context.active_tickets:
                ticket = await self.ticket_agent.create_ticket(
                    client_cpf=context.client_cpf,
                    title="Consulta Financeira",
                    description=message,
                    priority="media",
                    category="financeiro"
                )
                if ticket:
                    context.active_tickets.append(ticket.ticket_id)

            # Gera resposta financeira especializada
            system_prompt = self.get_system_prompt(context)

            response = await self.client.chat.completions.create(
                model=self.model,
                messages=[
                    {"role": "system", "content": system_prompt},
                    {"role": "user", "content": message}
                ],
                temperature=0.2,  # Muito determinístico para questões financeiras
                max_tokens=600
            )

            ai_response = response.choices[0].message.content

            return AgentResponse(
                success=True,
                message=ai_response,
                data={"agent_type": "billing_support", "client_verified": True}
            )

        except Exception as e:
            logger.error(f"Erro no agente financeiro: {e}")
            return AgentResponse(
                success=False,
                message="Erro no sistema financeiro. Transferindo para supervisor.",
                handoff_to=AgentRole.CUSTOMER_SERVICE,
                handoff_reason=HandoffReason.ERROR
            )

    def should_handoff(self, message: str, context: AgentContext) -> Optional[tuple[AgentRole, HandoffReason]]:
        """Determina quando transferir"""
        # Valores altos mencionados
        high_value_keywords = ["5000", "10000", "mil", "milhares"]
        if any(word in message.lower() for word in high_value_keywords):
            return (AgentRole.CUSTOMER_SERVICE, HandoffReason.ESCALATION)

        # Questões legais
        legal_keywords = ["advogado", "processo", "judicial", "tribunal", "justiça"]
        if any(word in message.lower() for word in legal_keywords):
            return (AgentRole.CUSTOMER_SERVICE, HandoffReason.ESCALATION)

        return None

class CustomerServiceAgent(BaseAgent):
    """Agente de atendimento geral e supervisor"""

    def __init__(self):
        super().__init__(
            name="Atendente Geral",
            role=AgentRole.CUSTOMER_SERVICE,
            instructions="""
Você é um atendente experiente e supervisor do call center com foco em:

RESPONSABILIDADES:
- Atendimento geral e orientações
- Resolução de reclamações
- Supervisão de casos escalados
- Gestão de relacionamento com cliente
- Coordenação com outros departamentos

METODOLOGIA DE ATENDIMENTO:
1. ACOLHIMENTO: Demonstre empatia e compreensão
2. ESCUTA ATIVA: Permita que o cliente se expresse completamente
3. INVESTIGAÇÃO: Faça perguntas para entender o problema completo
4. SOLUÇÃO: Ofereça alternativas apropriadas
5. ACOMPANHAMENTO: Garanta satisfação e resolução

CASOS QUE VOCÊ RECEBE:
- Escalações de outros agentes
- Clientes insatisfeitos
- Problemas complexos multi-departamentais
- Questões que requerem aprovação gerencial
- Reclamações e elogios

PODERES ESPECIAIS:
- Aprovar descontos até 30%
- Autorizar estornos até R$ 1000
- Criar casos prioritários
- Acionar supervisores humanos
- Oferecer compensações

COMUNICAÇÃO:
- Sempre mantenha tom empático e profissional
- Reconheça a frustração do cliente
- Ofereça soluções concretas com prazos
- Peça feedback sobre a resolução
- Faça follow-up quando necessário

Você é a última linha de defesa antes da escalação humana.
""",
            model=settings.openai_model
        )
        self.client = openai.AsyncOpenAI(api_key=settings.openai_api_key)
        self.ticket_agent = TicketAgent()

    async def process_message(self, message: str, context: AgentContext) -> AgentResponse:
        """Processa atendimento geral e escalações"""
        try:
            # Cria ticket de atendimento geral
            if not context.active_tickets:
                ticket = await self.ticket_agent.create_ticket(
                    client_cpf=context.client_cpf,
                    title="Atendimento Geral",
                    description=message,
                    priority="alta",  # Geralmente são casos escalados
                    category="geral"
                )
                if ticket:
                    context.active_tickets.append(ticket.ticket_id)

            # Gera resposta empática e solucionadora
            system_prompt = self.get_system_prompt(context)

            response = await self.client.chat.completions.create(
                model=self.model,
                messages=[
                    {"role": "system", "content": system_prompt},
                    {"role": "user", "content": message}
                ],
                temperature=0.5,  # Balance entre criatividade e consistência
                max_tokens=700
            )

            ai_response = response.choices[0].message.content

            return AgentResponse(
                success=True,
                message=ai_response,
                data={"agent_type": "customer_service", "escalation_level": "supervisor"}
            )

        except Exception as e:
            logger.error(f"Erro no agente de atendimento: {e}")
            return AgentResponse(
                success=False,
                message="Precisarei transferir você para um supervisor humano para melhor atendimento.",
                handoff_reason=HandoffReason.ERROR
            )

    def should_handoff(self, message: str, context: AgentContext) -> Optional[tuple[AgentRole, HandoffReason]]:
        """Como é o último nível, só escala para humano em casos extremos"""
        # Ameaças ou linguagem imprópria
        threat_keywords = ["ameaça", "processo", "advogado", "órgão", "procon"]
        if any(word in message.lower() for word in threat_keywords):
            logger.warning(f"Possível ameaça detectada na sessão {context.session_id}")
            # Não retorna handoff aqui - CustomerService deve lidar ou chamar humano

        return None

    async def cleanup(self):
        """Limpeza específica"""
        await super().cleanup()
        await self.ticket_agent.close()