from typing import Dict, Any, Optional, List
from loguru import logger
import openai
from config import settings

from .base_agent import BaseAgent, AgentRole, AgentContext, AgentResponse, HandoffReason
from .problem_classifier import ProblemClassifier
from .cpf_agent import CPFAgent
from .ticket_agent import TicketAgent

class ManagerAgent(BaseAgent):
    """
    Agente Manager que coordena outros agentes especializados
    Implementa o padrão Manager dos OpenAI Agents
    """

    def __init__(self):
        super().__init__(
            name="Call Center Manager",
            role=AgentRole.MANAGER,
            instructions="""
Você é o gerente do call center, responsável por:

1. RECEBER E ANALISAR: Todas as solicitações dos clientes
2. CLASSIFICAR: O tipo de problema e urgência
3. DIRECIONAR: Para o agente especializado correto
4. COORDENAR: A comunicação entre agentes
5. SUPERVISIONAR: O progresso e qualidade do atendimento
6. ESCALAR: Para humanos quando necessário

ESPECIALIZAÇÕES DOS AGENTES:
- CPF Agent: Busca e validação de dados do cliente
- Ticket Agent: Criação, atualização e consulta de tickets
- Problem Classifier: Classificação automática de problemas

CRITÉRIOS DE ESCALAÇÃO PARA HUMANO:
- Problemas de alta complexidade
- Cliente insatisfeito após 3 tentativas
- Questões que requerem aprovação gerencial
- Problemas técnicos críticos

Sempre mantenha um tom profissional, empático e eficiente.
""",
            model=settings.openai_model
        )

        # Inicializa agentes especializados
        self.classifier = ProblemClassifier()
        self.cpf_agent = CPFAgent()
        self.ticket_agent = TicketAgent()

        # Configuração do cliente OpenAI
        self.client = openai.AsyncOpenAI(api_key=settings.openai_api_key)

    async def process_message(self, message: str, context: AgentContext) -> AgentResponse:
        """
        Processa mensagem e coordena outros agentes conforme necessário
        """
        try:
            # Validação de entrada
            if not await self.validate_input(message, context):
                return AgentResponse(
                    success=False,
                    message="Mensagem inválida ou viola políticas de segurança."
                )

            logger.info(f"Manager processando mensagem para sessão {context.session_id}")

            # Atualiza contexto com timestamp
            context.metadata["current_time"] = logger._core.now().isoformat()

            # Primeiro atendimento - identificação do cliente
            if not context.client_cpf and self._contains_cpf(message):
                return await self._handle_client_identification(message, context)

            # Se já tem cliente identificado, classifica o problema
            if context.client_cpf and not context.current_problem:
                return await self._handle_problem_classification(message, context)

            # Se já tem problema classificado, direciona para agente especializado
            if context.current_problem:
                return await self._handle_specialized_request(message, context)

            # Caso geral - análise e resposta direta
            return await self._handle_general_inquiry(message, context)

        except Exception as e:
            logger.error(f"Erro no Manager Agent: {e}")
            return AgentResponse(
                success=False,
                message="Ocorreu um erro interno. Um agente humano será notificado.",
                handoff_to=AgentRole.CUSTOMER_SERVICE,
                handoff_reason=HandoffReason.ERROR
            )

    async def _handle_client_identification(self, message: str, context: AgentContext) -> AgentResponse:
        """Identifica cliente pelo CPF"""
        try:
            # Extrai CPF da mensagem
            cpf = self._extract_cpf(message)
            if not cpf:
                return AgentResponse(
                    success=True,
                    message="Por favor, informe seu CPF para que eu possa localizá-lo em nosso sistema."
                )

            # Busca dados do cliente
            client_data = await self.cpf_agent.search_client_by_cpf(cpf)

            if client_data:
                # Cliente encontrado
                self.update_context(context, {
                    "client_cpf": cpf,
                    "client_data": client_data.dict()
                })

                return AgentResponse(
                    success=True,
                    message=f"Olá {client_data.name}! Localizei sua conta. Como posso ajudá-lo hoje?",
                    data={"client_identified": True, "client_name": client_data.name},
                    context_updates={"client_cpf": cpf, "client_data": client_data.dict()}
                )
            else:
                # Cliente não encontrado
                return AgentResponse(
                    success=True,
                    message="Não encontrei sua conta com esse CPF. Poderia verificar se está correto? Ou posso transferi-lo para um agente para cadastro."
                )

        except Exception as e:
            logger.error(f"Erro na identificação do cliente: {e}")
            return AgentResponse(
                success=False,
                message="Houve um problema ao buscar seus dados. Vou transferi-lo para um agente.",
                handoff_to=AgentRole.CUSTOMER_SERVICE,
                handoff_reason=HandoffReason.ERROR
            )

    async def _handle_problem_classification(self, message: str, context: AgentContext) -> AgentResponse:
        """Classifica o problema do cliente"""
        try:
            # Classifica o problema
            classification = await self.classifier.classify_problem(message, context.client_data)

            self.update_context(context, {
                "current_problem": {
                    "type": classification.problem_type.value,
                    "intent": classification.intent.value,
                    "urgency": classification.urgency.value,
                    "description": message
                }
            })

            # Resposta baseada na classificação
            response_message = f"Entendi que você precisa de ajuda com {classification.problem_type.value}. "

            # Direciona para agente especializado se necessário
            if classification.problem_type.value in ["problema_tecnico", "reclamacao"]:
                return AgentResponse(
                    success=True,
                    message=response_message + "Vou conectá-lo com nosso especialista técnico.",
                    handoff_to=AgentRole.TECHNICAL_SUPPORT,
                    handoff_reason=HandoffReason.SPECIALIZED_KNOWLEDGE,
                    data={"classification": classification.dict()}
                )
            elif classification.problem_type.value in ["consulta_financeira"]:
                return AgentResponse(
                    success=True,
                    message=response_message + "Vou conectá-lo com nosso especialista financeiro.",
                    handoff_to=AgentRole.BILLING_SUPPORT,
                    handoff_reason=HandoffReason.SPECIALIZED_KNOWLEDGE,
                    data={"classification": classification.dict()}
                )
            else:
                # Pode ser resolvido pelo manager
                return await self._generate_direct_response(message, context)

        except Exception as e:
            logger.error(f"Erro na classificação do problema: {e}")
            return AgentResponse(
                success=True,
                message="Vou transferi-lo para um de nossos agentes especializados.",
                handoff_to=AgentRole.CUSTOMER_SERVICE,
                handoff_reason=HandoffReason.ERROR
            )

    async def _handle_specialized_request(self, message: str, context: AgentContext) -> AgentResponse:
        """Direciona para agente especializado baseado no problema atual"""
        problem_type = context.current_problem.get("type")

        # Cria ticket se necessário
        if problem_type in ["problema_tecnico", "reclamacao"] and not context.active_tickets:
            ticket = await self.ticket_agent.create_ticket(
                client_cpf=context.client_cpf,
                title=f"Atendimento - {problem_type}",
                description=context.current_problem.get("description"),
                priority=context.current_problem.get("urgency"),
                category=problem_type
            )

            if ticket:
                context.active_tickets.append(ticket.ticket_id)
                self.update_context(context, {"active_tickets": context.active_tickets})

        return AgentResponse(
            success=True,
            message="Transferindo para agente especializado...",
            handoff_to=self._get_specialist_for_problem(problem_type),
            handoff_reason=HandoffReason.SPECIALIZED_KNOWLEDGE,
            data={"problem_context": context.current_problem}
        )

    async def _handle_general_inquiry(self, message: str, context: AgentContext) -> AgentResponse:
        """Responde a consultas gerais usando LLM"""
        return await self._generate_direct_response(message, context)

    async def _generate_direct_response(self, message: str, context: AgentContext) -> AgentResponse:
        """Gera resposta direta usando OpenAI"""
        try:
            system_prompt = self.get_system_prompt(context)

            response = await self.client.chat.completions.create(
                model=self.model,
                messages=[
                    {"role": "system", "content": system_prompt},
                    {"role": "user", "content": message}
                ],
                temperature=0.7,
                max_tokens=500
            )

            ai_response = response.choices[0].message.content

            return AgentResponse(
                success=True,
                message=ai_response,
                data={"generated_by": "manager_llm"}
            )

        except Exception as e:
            logger.error(f"Erro ao gerar resposta: {e}")
            return AgentResponse(
                success=False,
                message="Desculpe, houve um problema ao processar sua solicitação. Vou transferi-lo para um agente.",
                handoff_to=AgentRole.CUSTOMER_SERVICE,
                handoff_reason=HandoffReason.ERROR
            )

    def _contains_cpf(self, message: str) -> bool:
        """Verifica se a mensagem contém CPF"""
        import re
        # Padrão para CPF com ou sem formatação
        cpf_pattern = r'(?:\d{3}\.?\d{3}\.?\d{3}-?\d{2})'
        return bool(re.search(cpf_pattern, message))

    def _extract_cpf(self, message: str) -> Optional[str]:
        """Extrai CPF da mensagem"""
        import re
        cpf_pattern = r'(\d{3}\.?\d{3}\.?\d{3}-?\d{2})'
        match = re.search(cpf_pattern, message)
        if match:
            return re.sub(r'[^\d]', '', match.group(1))
        return None

    def _get_specialist_for_problem(self, problem_type: str) -> AgentRole:
        """Determina qual especialista deve atender o problema"""
        mapping = {
            "problema_tecnico": AgentRole.TECHNICAL_SUPPORT,
            "consulta_financeira": AgentRole.BILLING_SUPPORT,
            "reclamacao": AgentRole.CUSTOMER_SERVICE,
            "gestao_conta": AgentRole.CUSTOMER_SERVICE,
            "solicitacao_servico": AgentRole.CUSTOMER_SERVICE
        }
        return mapping.get(problem_type, AgentRole.CUSTOMER_SERVICE)

    def should_handoff(self, message: str, context: AgentContext) -> Optional[tuple[AgentRole, HandoffReason]]:
        """Determina quando transferir para humano"""

        # Verifica se cliente está frustrado
        frustration_keywords = ["irritado", "chateado", "péssimo", "horrível", "supervisor", "gerente"]
        if any(word in message.lower() for word in frustration_keywords):
            return (AgentRole.CUSTOMER_SERVICE, HandoffReason.ESCALATION)

        # Verifica tentativas múltiplas sem resolução
        if len(context.conversation_history) > 10:
            return (AgentRole.CUSTOMER_SERVICE, HandoffReason.ESCALATION)

        return None

    async def cleanup(self):
        """Limpeza de recursos"""
        await super().cleanup()
        await self.cpf_agent.close()
        await self.ticket_agent.close()