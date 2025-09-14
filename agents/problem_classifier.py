from typing import Dict, List, Optional, Tuple
from pydantic import BaseModel
from enum import Enum
import re
from loguru import logger

class ProblemType(str, Enum):
    TECHNICAL_ISSUE = "problema_tecnico"
    BILLING_INQUIRY = "consulta_financeira"
    ACCOUNT_MANAGEMENT = "gestao_conta"
    GENERAL_INFORMATION = "informacao_geral"
    COMPLAINT = "reclamacao"
    SERVICE_REQUEST = "solicitacao_servico"
    UNKNOWN = "desconhecido"

class Urgency(str, Enum):
    LOW = "baixa"
    MEDIUM = "media"
    HIGH = "alta"
    CRITICAL = "critica"

class Intent(str, Enum):
    # Intenções técnicas
    REPORT_BUG = "reportar_bug"
    LOGIN_ISSUE = "problema_login"
    SYSTEM_DOWN = "sistema_fora"
    PASSWORD_RESET = "resetar_senha"
    
    # Intenções financeiras
    CHECK_BALANCE = "consultar_saldo"
    BILLING_QUESTION = "duvida_fatura"
    PAYMENT_ISSUE = "problema_pagamento"
    REFUND_REQUEST = "solicitar_reembolso"
    
    # Gestão de conta
    UPDATE_INFO = "atualizar_dados"
    ACCOUNT_BLOCK = "bloquear_conta"
    ACCOUNT_UNBLOCK = "desbloquear_conta"
    CHANGE_PLAN = "alterar_plano"
    
    # Geral
    GET_INFO = "obter_informacao"
    MAKE_COMPLAINT = "fazer_reclamacao"
    CANCEL_SERVICE = "cancelar_servico"
    TALK_TO_HUMAN = "falar_humano"

class ClassificationResult(BaseModel):
    problem_type: ProblemType
    urgency: Urgency
    intent: Intent
    confidence: float
    keywords_found: List[str]
    requires_human: bool
    suggested_actions: List[str]

class ProblemClassifier:
    def __init__(self):
        self.keywords_map = self._build_keywords_map()
        self.urgency_keywords = self._build_urgency_keywords()
        self.human_transfer_keywords = [
            "falar com humano", "atendente", "pessoa", "gerente",
            "supervisor", "não entendi", "não está funcionando",
            "muito complicado", "quero cancelar", "insatisfeito"
        ]
    
    def classify_problem(self, text: str) -> ClassificationResult:
        """
        Classifica o problema baseado no texto fornecido
        """
        text_lower = text.lower()
        
        # Encontra palavras-chave
        found_keywords = []
        intent_scores = {}
        
        for intent, keywords in self.keywords_map.items():
            score = 0
            for keyword in keywords:
                if keyword in text_lower:
                    found_keywords.append(keyword)
                    score += 1
            
            if score > 0:
                intent_scores[intent] = score / len(keywords)
        
        # Determina intenção principal
        if intent_scores:
            primary_intent = max(intent_scores, key=intent_scores.get)
            confidence = intent_scores[primary_intent]
        else:
            primary_intent = Intent.GET_INFO
            confidence = 0.1
        
        # Mapeia intenção para tipo de problema
        problem_type = self._map_intent_to_problem_type(primary_intent)
        
        # Determina urgência
        urgency = self._classify_urgency(text_lower)
        
        # Verifica se precisa transferir para humano
        requires_human = self._should_transfer_to_human(text_lower, urgency, confidence)
        
        # Sugere ações
        suggested_actions = self._suggest_actions(primary_intent, problem_type)
        
        return ClassificationResult(
            problem_type=problem_type,
            urgency=urgency,
            intent=primary_intent,
            confidence=confidence,
            keywords_found=found_keywords,
            requires_human=requires_human,
            suggested_actions=suggested_actions
        )
    
    def extract_entities(self, text: str) -> Dict[str, Optional[str]]:
        """
        Extrai entidades do texto (CPF, telefone, etc.)
        """
        entities = {}
        
        # CPF
        cpf_pattern = r'\b\d{3}\.?\d{3}\.?\d{3}-?\d{2}\b'
        cpf_match = re.search(cpf_pattern, text)
        entities['cpf'] = cpf_match.group() if cpf_match else None
        
        # Telefone
        phone_pattern = r'\(?\d{2}\)?\s?\d{4,5}-?\d{4}'
        phone_match = re.search(phone_pattern, text)
        entities['phone'] = phone_match.group() if phone_match else None
        
        # Email
        email_pattern = r'\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Z|a-z]{2,}\b'
        email_match = re.search(email_pattern, text)
        entities['email'] = email_match.group() if email_match else None
        
        return entities
    
    def _build_keywords_map(self) -> Dict[Intent, List[str]]:
        """
        Constrói mapa de palavras-chave para cada intenção
        """
        return {
            # Técnico
            Intent.REPORT_BUG: ["bug", "erro", "problema", "falha", "não funciona"],
            Intent.LOGIN_ISSUE: ["login", "entrar", "acesso", "senha incorreta"],
            Intent.SYSTEM_DOWN: ["sistema fora", "sistema parado", "fora do ar", "indisponível"],
            Intent.PASSWORD_RESET: ["senha", "recuperar senha", "esqueci senha", "resetar"],
            
            # Financeiro
            Intent.CHECK_BALANCE: ["saldo", "consultar saldo", "quanto tenho"],
            Intent.BILLING_QUESTION: ["fatura", "conta", "cobrança", "valor cobrado"],
            Intent.PAYMENT_ISSUE: ["pagamento", "pagar", "débito", "cartão"],
            Intent.REFUND_REQUEST: ["reembolso", "devolução", "estorno"],
            
            # Conta
            Intent.UPDATE_INFO: ["atualizar", "alterar dados", "mudar endereço"],
            Intent.ACCOUNT_BLOCK: ["bloquear", "suspender", "desativar"],
            Intent.ACCOUNT_UNBLOCK: ["desbloquear", "ativar", "liberar"],
            Intent.CHANGE_PLAN: ["plano", "mudar plano", "upgrade", "downgrade"],
            
            # Geral
            Intent.GET_INFO: ["informação", "como", "o que é", "explicar"],
            Intent.MAKE_COMPLAINT: ["reclamação", "reclamar", "insatisfeito", "problema com"],
            Intent.CANCEL_SERVICE: ["cancelar", "encerrar", "não quero mais"],
            Intent.TALK_TO_HUMAN: ["humano", "atendente", "pessoa", "gerente"]
        }
    
    def _build_urgency_keywords(self) -> Dict[Urgency, List[str]]:
        """
        Palavras-chave para classificar urgência
        """
        return {
            Urgency.CRITICAL: ["urgente", "emergência", "crítico", "agora", "imediatamente"],
            Urgency.HIGH: ["importante", "rápido", "logo", "preciso resolver"],
            Urgency.MEDIUM: ["quando possível", "pode ser", "normal"],
            Urgency.LOW: ["dúvida", "informação", "curiosidade", "futuro"]
        }
    
    def _classify_urgency(self, text: str) -> Urgency:
        """
        Classifica urgência baseada no texto
        """
        for urgency, keywords in self.urgency_keywords.items():
            if any(keyword in text for keyword in keywords):
                return urgency
        
        # Urgência baseada em contexto
        if any(word in text for word in ["não consigo", "parado", "bloqueado"]):
            return Urgency.HIGH
        
        return Urgency.MEDIUM
    
    def _map_intent_to_problem_type(self, intent: Intent) -> ProblemType:
        """
        Mapeia intenção para tipo de problema
        """
        mapping = {
            Intent.REPORT_BUG: ProblemType.TECHNICAL_ISSUE,
            Intent.LOGIN_ISSUE: ProblemType.TECHNICAL_ISSUE,
            Intent.SYSTEM_DOWN: ProblemType.TECHNICAL_ISSUE,
            Intent.PASSWORD_RESET: ProblemType.TECHNICAL_ISSUE,
            
            Intent.CHECK_BALANCE: ProblemType.BILLING_INQUIRY,
            Intent.BILLING_QUESTION: ProblemType.BILLING_INQUIRY,
            Intent.PAYMENT_ISSUE: ProblemType.BILLING_INQUIRY,
            Intent.REFUND_REQUEST: ProblemType.BILLING_INQUIRY,
            
            Intent.UPDATE_INFO: ProblemType.ACCOUNT_MANAGEMENT,
            Intent.ACCOUNT_BLOCK: ProblemType.ACCOUNT_MANAGEMENT,
            Intent.ACCOUNT_UNBLOCK: ProblemType.ACCOUNT_MANAGEMENT,
            Intent.CHANGE_PLAN: ProblemType.ACCOUNT_MANAGEMENT,
            
            Intent.MAKE_COMPLAINT: ProblemType.COMPLAINT,
            Intent.CANCEL_SERVICE: ProblemType.SERVICE_REQUEST,
            Intent.GET_INFO: ProblemType.GENERAL_INFORMATION,
            Intent.TALK_TO_HUMAN: ProblemType.GENERAL_INFORMATION
        }
        
        return mapping.get(intent, ProblemType.UNKNOWN)
    
    def _should_transfer_to_human(self, text: str, urgency: Urgency, confidence: float) -> bool:
        """
        Determina se deve transferir para atendente humano
        """
        # Transferir se explicitamente solicitado
        if any(keyword in text for keyword in self.human_transfer_keywords):
            return True
        
        # Transferir se urgência crítica
        if urgency == Urgency.CRITICAL:
            return True
        
        # Transferir se confiança muito baixa
        if confidence < 0.3:
            return True
        
        # Transferir para cancelamentos
        if any(word in text for word in ["cancelar", "encerrar conta", "não quero mais"]):
            return True
        
        return False
    
    def _suggest_actions(self, intent: Intent, problem_type: ProblemType) -> List[str]:
        """
        Sugere ações baseadas na classificação
        """
        action_map = {
            Intent.CHECK_BALANCE: ["buscar_dados_cliente", "consultar_saldo"],
            Intent.BILLING_QUESTION: ["buscar_dados_cliente", "consultar_faturas"],
            Intent.LOGIN_ISSUE: ["verificar_credenciais", "enviar_reset_senha"],
            Intent.REPORT_BUG: ["criar_ticket", "escalar_tecnico"],
            Intent.ACCOUNT_UNBLOCK: ["verificar_motivo_bloqueio", "processo_desbloqueio"],
            Intent.TALK_TO_HUMAN: ["transferir_atendente"],
            Intent.CANCEL_SERVICE: ["transferir_retenção"],
            Intent.MAKE_COMPLAINT: ["criar_ticket", "transferir_supervisor"]
        }
        
        return action_map.get(intent, ["criar_ticket", "buscar_informacoes"])