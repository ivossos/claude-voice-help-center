from typing import Dict, List, Optional, Any
from pydantic import BaseModel
from loguru import logger
import asyncio

from agents.cpf_agent import CPFAgent, ClientData
from agents.ticket_agent import TicketAgent, Ticket, TicketCategory, TicketPriority
from agents.problem_classifier import ProblemClassifier, ClassificationResult, Intent
from integrations.api_client import ExternalAPIIntegration
from config import settings

class SessionContext(BaseModel):
    session_id: str
    client_data: Optional[ClientData] = None
    classification: Optional[ClassificationResult] = None
    tickets: List[Ticket] = []
    conversation_history: List[Dict[str, str]] = []
    should_transfer_to_human: bool = False
    transfer_reason: Optional[str] = None

class ActionResult(BaseModel):
    success: bool
    message: str
    data: Optional[Dict[str, Any]] = None
    requires_human_transfer: bool = False

class AgentOrchestrator:
    def __init__(self):
        self.cpf_agent = CPFAgent()
        self.ticket_agent = TicketAgent()
        self.classifier = ProblemClassifier()
        self.external_api = ExternalAPIIntegration()
        self.active_sessions: Dict[str, SessionContext] = {}
        
    async def process_conversation(
        self,
        session_id: str,
        user_input: str,
        audio_transcript: str = None
    ) -> ActionResult:
        """
        Processa conversa completa do usuário
        """
        try:
            # Obtém ou cria contexto da sessão
            context = self._get_or_create_session(session_id)
            
            # Usa transcript de áudio se disponível
            text_to_process = audio_transcript or user_input
            
            # Adiciona à história da conversa
            context.conversation_history.append({
                "role": "user",
                "content": text_to_process,
                "timestamp": str(asyncio.get_event_loop().time())
            })
            
            # Classifica o problema
            classification = self.classifier.classify_problem(text_to_process)
            context.classification = classification
            
            logger.info(f"Problema classificado: {classification.problem_type} | Intenção: {classification.intent}")
            
            # Executa ações baseadas na classificação
            result = await self._execute_actions(context, text_to_process)
            
            # Adiciona resposta à história
            context.conversation_history.append({
                "role": "assistant",
                "content": result.message,
                "timestamp": str(asyncio.get_event_loop().time())
            })
            
            # Verifica se deve transferir para humano
            if classification.requires_human or result.requires_human_transfer:
                context.should_transfer_to_human = True
                context.transfer_reason = "Solicitação do cliente ou situação complexa"
                result.requires_human_transfer = True
            
            return result
            
        except Exception as e:
            logger.error(f"Erro no processamento da conversa: {e}")
            return ActionResult(
                success=False,
                message="Desculpe, ocorreu um erro interno. Transferindo para atendente humano.",
                requires_human_transfer=True
            )
    
    async def _execute_actions(self, context: SessionContext, text: str) -> ActionResult:
        """
        Executa ações baseadas na classificação do problema
        """
        classification = context.classification
        
        if not classification:
            return ActionResult(
                success=False,
                message="Não foi possível entender sua solicitação.",
                requires_human_transfer=True
            )
        
        # Extrai entidades (CPF, telefone, etc.)
        entities = self.classifier.extract_entities(text)
        
        # Executa ações específicas baseadas na intenção
        if classification.intent == Intent.CHECK_BALANCE:
            return await self._handle_balance_inquiry(context, entities)
        
        elif classification.intent == Intent.LOGIN_ISSUE:
            return await self._handle_login_issue(context, entities)
        
        elif classification.intent == Intent.BILLING_QUESTION:
            return await self._handle_billing_question(context, entities)
        
        elif classification.intent == Intent.REPORT_BUG:
            return await self._handle_bug_report(context, text)
        
        elif classification.intent == Intent.ACCOUNT_UNBLOCK:
            return await self._handle_account_unblock(context, entities)
        
        elif classification.intent == Intent.TALK_TO_HUMAN:
            return ActionResult(
                success=True,
                message="Claro! Vou transferir você para um atendente humano. Aguarde um momento.",
                requires_human_transfer=True
            )
        
        elif classification.intent == Intent.CANCEL_SERVICE:
            return ActionResult(
                success=True,
                message="Entendo que você deseja cancelar o serviço. Vou transferir você para nossa equipe de retenção que poderá te ajudar melhor.",
                requires_human_transfer=True
            )
        
        else:
            # Cria ticket genérico e fornece informações
            return await self._handle_general_inquiry(context, text)
    
    async def _handle_balance_inquiry(self, context: SessionContext, entities: Dict[str, str]) -> ActionResult:
        """
        Processa consulta de saldo
        """
        cpf = entities.get('cpf')
        
        if not cpf:
            return ActionResult(
                success=False,
                message="Para consultar seu saldo, preciso do seu CPF. Poderia informá-lo?"
            )
        
        # Busca dados do cliente
        client_data = await self.cpf_agent.search_client_by_cpf(cpf)
        
        if not client_data:
            return ActionResult(
                success=False,
                message="Não encontrei seus dados com esse CPF. Vou transferir você para verificação manual.",
                requires_human_transfer=True
            )
        
        context.client_data = client_data
        
        # Simula consulta de saldo (integraria com sistema real)
        return ActionResult(
            success=True,
            message=f"Olá {client_data.name}! Consultei seus dados e sua conta está {client_data.account_status}. Para informações específicas de saldo, vou conectar você com nossa equipe especializada.",
            data={"client_name": client_data.name, "account_status": client_data.account_status}
        )
    
    async def _handle_login_issue(self, context: SessionContext, entities: Dict[str, str]) -> ActionResult:
        """
        Processa problemas de login
        """
        cpf = entities.get('cpf')
        
        if cpf:
            client_data = await self.cpf_agent.search_client_by_cpf(cpf)
            context.client_data = client_data
        
        # Cria ticket para problema técnico
        ticket = await self.ticket_agent.create_ticket(
            title="Problema no Login",
            description="Cliente relatou dificuldades para fazer login no sistema",
            category=TicketCategory.TECHNICAL,
            priority=TicketPriority.HIGH,
            client_cpf=cpf,
            client_name=client_data.name if client_data else None
        )
        
        if ticket:
            context.tickets.append(ticket)
        
        return ActionResult(
            success=True,
            message="Entendo que você está com problemas para fazer login. Criei um ticket para resolver isso rapidamente. Enquanto isso, você pode tentar usar a opção 'Esqueci minha senha' no site. Se não funcionar, vou transferir para suporte técnico.",
            data={"ticket_id": ticket.id if ticket else None}
        )
    
    async def _handle_billing_question(self, context: SessionContext, entities: Dict[str, str]) -> ActionResult:
        """
        Processa dúvidas sobre cobrança
        """
        cpf = entities.get('cpf')
        
        if not cpf:
            return ActionResult(
                success=False,
                message="Para verificar informações da sua fatura, preciso do seu CPF."
            )
        
        client_data = await self.cpf_agent.search_client_by_cpf(cpf)
        
        if client_data:
            context.client_data = client_data
            
            # Busca tickets existentes do cliente
            tickets = await self.ticket_agent.get_tickets_by_cpf(cpf)
            context.tickets = tickets
            
            return ActionResult(
                success=True,
                message=f"Olá {client_data.name}! Vejo que você tem dúvidas sobre cobrança. Vou conectar você com nossa equipe financeira que tem acesso completo às suas faturas e pode esclarecer tudo.",
                data={"client_name": client_data.name, "existing_tickets": len(tickets)}
            )
        
        return ActionResult(
            success=False,
            message="Não encontrei seus dados. Vou transferir para verificação manual.",
            requires_human_transfer=True
        )
    
    async def _handle_bug_report(self, context: SessionContext, text: str) -> ActionResult:
        """
        Processa reporte de bugs
        """
        # Classifica prioridade baseada na descrição
        priority = self.ticket_agent.classify_priority_by_keywords(text)
        
        # Cria ticket
        ticket = await self.ticket_agent.create_ticket(
            title="Relatório de Bug",
            description=text,
            category=TicketCategory.TECHNICAL,
            priority=priority,
            client_cpf=context.client_data.cpf if context.client_data else None,
            client_name=context.client_data.name if context.client_data else None
        )
        
        if ticket:
            context.tickets.append(ticket)
        
        urgency_msg = ""
        if priority == TicketPriority.CRITICAL:
            urgency_msg = " Como é um problema crítico, vou também conectar você imediatamente com nossa equipe técnica."
        
        return ActionResult(
            success=True,
            message=f"Obrigado por reportar esse problema! Criei o ticket #{ticket.id if ticket else 'TEMP'} e nossa equipe técnica vai investigar.{urgency_msg}",
            data={"ticket_id": ticket.id if ticket else None, "priority": priority.value},
            requires_human_transfer=priority == TicketPriority.CRITICAL
        )
    
    async def _handle_account_unblock(self, context: SessionContext, entities: Dict[str, str]) -> ActionResult:
        """
        Processa solicitação de desbloqueio
        """
        cpf = entities.get('cpf')
        
        if not cpf:
            return ActionResult(
                success=False,
                message="Para processar o desbloqueio, preciso verificar seu CPF primeiro."
            )
        
        client_data = await self.cpf_agent.search_client_by_cpf(cpf)
        
        if client_data:
            context.client_data = client_data
            
            if client_data.account_status == "bloqueado":
                # Cria ticket para desbloqueio
                ticket = await self.ticket_agent.create_ticket(
                    title="Solicitação de Desbloqueio",
                    description="Cliente solicitou desbloqueio da conta",
                    category=TicketCategory.ACCOUNT,
                    priority=TicketPriority.HIGH,
                    client_cpf=cpf,
                    client_name=client_data.name
                )
                
                return ActionResult(
                    success=True,
                    message=f"Olá {client_data.name}! Vejo que sua conta está bloqueada. Criei uma solicitação de desbloqueio e vou transferir você para nossa equipe especializada que poderá verificar o motivo e resolver rapidamente.",
                    data={"ticket_id": ticket.id if ticket else None},
                    requires_human_transfer=True
                )
            else:
                return ActionResult(
                    success=True,
                    message=f"Olá {client_data.name}! Sua conta já está {client_data.account_status}. Se você está enfrentando algum problema específico, posso ajudar a resolver."
                )
        
        return ActionResult(
            success=False,
            message="Não encontrei seus dados. Vou transferir para verificação.",
            requires_human_transfer=True
        )
    
    async def _handle_general_inquiry(self, context: SessionContext, text: str) -> ActionResult:
        """
        Processa consultas gerais
        """
        # Tenta buscar informação na base de conhecimento
        kb_article = await self.external_api.get_knowledge_base_article(text)
        
        if kb_article:
            return ActionResult(
                success=True,
                message=f"Encontrei informações sobre sua dúvida: {kb_article['title']}. {kb_article['content'][:200]}... Se precisar de mais detalhes, posso conectar você com um especialista.",
                data={"article": kb_article}
            )
        
        # Cria ticket genérico
        category = self.ticket_agent.classify_category_by_keywords(text)
        priority = self.ticket_agent.classify_priority_by_keywords(text)
        
        ticket = await self.ticket_agent.create_ticket(
            title="Consulta Geral",
            description=text,
            category=category,
            priority=priority,
            client_cpf=context.client_data.cpf if context.client_data else None,
            client_name=context.client_data.name if context.client_data else None
        )
        
        return ActionResult(
            success=True,
            message=f"Registrei sua solicitação! Criei o ticket #{ticket.id if ticket else 'TEMP'} e nossa equipe vai analisar. Se for algo que posso resolver agora, pode detalhar mais sua dúvida.",
            data={"ticket_id": ticket.id if ticket else None}
        )
    
    def _get_or_create_session(self, session_id: str) -> SessionContext:
        """
        Obtém ou cria contexto da sessão
        """
        if session_id not in self.active_sessions:
            self.active_sessions[session_id] = SessionContext(session_id=session_id)
        
        return self.active_sessions[session_id]
    
    async def get_session_summary(self, session_id: str) -> Dict[str, Any]:
        """
        Retorna resumo da sessão para transferência
        """
        context = self.active_sessions.get(session_id)
        
        if not context:
            return {"error": "Sessão não encontrada"}
        
        return {
            "session_id": session_id,
            "client_data": context.client_data.dict() if context.client_data else None,
            "classification": context.classification.dict() if context.classification else None,
            "tickets_created": [ticket.dict() for ticket in context.tickets],
            "conversation_history": context.conversation_history,
            "transfer_reason": context.transfer_reason
        }
    
    async def cleanup_session(self, session_id: str):
        """
        Limpa dados da sessão
        """
        if session_id in self.active_sessions:
            context = self.active_sessions[session_id]
            
            # Atualiza última interação se há dados do cliente
            if context.client_data:
                summary = f"Conversa via call center - {len(context.conversation_history)} interações"
                await self.cpf_agent.update_last_interaction(
                    context.client_data.cpf, 
                    summary
                )
            
            del self.active_sessions[session_id]
    
    async def close(self):
        """
        Fecha todas as conexões
        """
        await self.cpf_agent.close()
        await self.ticket_agent.close()
        await self.external_api.close()