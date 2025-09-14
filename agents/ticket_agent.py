from typing import Dict, Optional, List, Any
from pydantic import BaseModel
from enum import Enum
import httpx
from datetime import datetime
import uuid
from loguru import logger

from config import settings

class TicketPriority(str, Enum):
    LOW = "baixa"
    MEDIUM = "media"
    HIGH = "alta"
    CRITICAL = "critica"

class TicketStatus(str, Enum):
    OPEN = "aberto"
    IN_PROGRESS = "em_andamento"
    WAITING = "aguardando_cliente"
    RESOLVED = "resolvido"
    CLOSED = "fechado"

class TicketCategory(str, Enum):
    TECHNICAL = "tecnico"
    BILLING = "financeiro"
    GENERAL = "geral"
    COMPLAINT = "reclamacao"
    ACCOUNT = "conta"

class Ticket(BaseModel):
    id: str
    title: str
    description: str
    category: TicketCategory
    priority: TicketPriority
    status: TicketStatus
    client_cpf: Optional[str] = None
    client_name: Optional[str] = None
    created_at: datetime
    updated_at: datetime
    assigned_to: Optional[str] = None
    resolution: Optional[str] = None

class TicketAgent:
    def __init__(self):
        self.api_url = settings.ticket_api_url
        self.api_key = settings.ticket_api_key
        self.client = httpx.AsyncClient()
    
    async def create_ticket(
        self,
        title: str,
        description: str,
        category: TicketCategory,
        priority: TicketPriority = TicketPriority.MEDIUM,
        client_cpf: Optional[str] = None,
        client_name: Optional[str] = None
    ) -> Optional[Ticket]:
        """
        Cria um novo ticket
        """
        try:
            ticket_data = {
                "id": str(uuid.uuid4()),
                "title": title,
                "description": description,
                "category": category.value,
                "priority": priority.value,
                "status": TicketStatus.OPEN.value,
                "client_cpf": client_cpf,
                "client_name": client_name,
                "created_at": datetime.now(),
                "updated_at": datetime.now()
            }
            
            # Se não há API configurada, retorna ticket mockado
            if not self.api_url:
                return await self._create_mock_ticket(ticket_data)
            
            headers = {"Authorization": f"Bearer {self.api_key}"}
            response = await self.client.post(
                f"{self.api_url}/tickets",
                headers=headers,
                json=ticket_data
            )
            
            if response.status_code == 201:
                data = response.json()
                return Ticket(**data)
            else:
                logger.error(f"Erro ao criar ticket: {response.status_code} - {response.text}")
                return None
                
        except Exception as e:
            logger.error(f"Erro ao criar ticket: {e}")
            return None
    
    async def get_tickets_by_cpf(self, cpf: str) -> List[Ticket]:
        """
        Busca tickets de um cliente pelo CPF
        """
        try:
            clean_cpf = cpf.replace(".", "").replace("-", "").replace(" ", "")
            
            if not self.api_url:
                return await self._get_mock_tickets_by_cpf(clean_cpf)
            
            headers = {"Authorization": f"Bearer {self.api_key}"}
            response = await self.client.get(
                f"{self.api_url}/tickets/client/{clean_cpf}",
                headers=headers
            )
            
            if response.status_code == 200:
                data = response.json()
                return [Ticket(**ticket) for ticket in data]
            else:
                logger.error(f"Erro ao buscar tickets: {response.status_code}")
                return []
                
        except Exception as e:
            logger.error(f"Erro ao buscar tickets: {e}")
            return []
    
    async def update_ticket_status(
        self,
        ticket_id: str,
        new_status: TicketStatus,
        resolution: Optional[str] = None
    ) -> bool:
        """
        Atualiza status de um ticket
        """
        try:
            update_data = {
                "status": new_status.value,
                "updated_at": datetime.now()
            }
            
            if resolution:
                update_data["resolution"] = resolution
            
            if not self.api_url:
                logger.info(f"Mock: Ticket {ticket_id} atualizado para {new_status.value}")
                return True
            
            headers = {"Authorization": f"Bearer {self.api_key}"}
            response = await self.client.patch(
                f"{self.api_url}/tickets/{ticket_id}",
                headers=headers,
                json=update_data
            )
            
            return response.status_code == 200
            
        except Exception as e:
            logger.error(f"Erro ao atualizar ticket: {e}")
            return False
    
    async def get_open_tickets_count(self) -> int:
        """
        Retorna número de tickets abertos
        """
        try:
            if not self.api_url:
                return 5  # Mock data
            
            headers = {"Authorization": f"Bearer {self.api_key}"}
            response = await self.client.get(
                f"{self.api_url}/tickets/stats/open-count",
                headers=headers
            )
            
            if response.status_code == 200:
                return response.json().get("count", 0)
            return 0
            
        except Exception as e:
            logger.error(f"Erro ao buscar contagem de tickets: {e}")
            return 0
    
    def classify_priority_by_keywords(self, description: str) -> TicketPriority:
        """
        Classifica prioridade baseada em palavras-chave
        """
        description_lower = description.lower()
        
        critical_keywords = ["urgente", "crítico", "emergência", "sistema fora", "não consigo acessar"]
        high_keywords = ["importante", "problema sério", "prejuízo", "erro grave"]
        low_keywords = ["dúvida", "sugestão", "melhoria", "quando possível"]
        
        if any(keyword in description_lower for keyword in critical_keywords):
            return TicketPriority.CRITICAL
        elif any(keyword in description_lower for keyword in high_keywords):
            return TicketPriority.HIGH
        elif any(keyword in description_lower for keyword in low_keywords):
            return TicketPriority.LOW
        else:
            return TicketPriority.MEDIUM
    
    def classify_category_by_keywords(self, description: str) -> TicketCategory:
        """
        Classifica categoria baseada em palavras-chave
        """
        description_lower = description.lower()
        
        technical_keywords = ["erro", "bug", "não funciona", "sistema", "aplicativo", "site", "login"]
        billing_keywords = ["cobrança", "fatura", "pagamento", "valor", "desconto", "reembolso"]
        account_keywords = ["conta", "senha", "dados", "cadastro", "perfil", "bloqueio"]
        complaint_keywords = ["reclamação", "insatisfeito", "problema com", "ruim"]
        
        if any(keyword in description_lower for keyword in technical_keywords):
            return TicketCategory.TECHNICAL
        elif any(keyword in description_lower for keyword in billing_keywords):
            return TicketCategory.BILLING
        elif any(keyword in description_lower for keyword in account_keywords):
            return TicketCategory.ACCOUNT
        elif any(keyword in description_lower for keyword in complaint_keywords):
            return TicketCategory.COMPLAINT
        else:
            return TicketCategory.GENERAL
    
    async def _create_mock_ticket(self, ticket_data: Dict[str, Any]) -> Ticket:
        """
        Cria ticket mockado para desenvolvimento
        """
        logger.info(f"Mock: Ticket criado - {ticket_data['title']}")
        return Ticket(**ticket_data)
    
    async def _get_mock_tickets_by_cpf(self, cpf: str) -> List[Ticket]:
        """
        Retorna tickets mockados para desenvolvimento
        """
        if cpf == "12345678901":
            return [
                Ticket(
                    id="ticket-001",
                    title="Problema no login",
                    description="Não consigo fazer login no sistema",
                    category=TicketCategory.TECHNICAL,
                    priority=TicketPriority.HIGH,
                    status=TicketStatus.OPEN,
                    client_cpf=cpf,
                    client_name="João Silva",
                    created_at=datetime.now(),
                    updated_at=datetime.now()
                ),
                Ticket(
                    id="ticket-002",
                    title="Dúvida sobre cobrança",
                    description="Valor da fatura está diferente do esperado",
                    category=TicketCategory.BILLING,
                    priority=TicketPriority.MEDIUM,
                    status=TicketStatus.RESOLVED,
                    client_cpf=cpf,
                    client_name="João Silva",
                    created_at=datetime.now(),
                    updated_at=datetime.now(),
                    resolution="Explicado que houve reajuste tarifário"
                )
            ]
        return []
    
    async def close(self):
        """
        Fecha conexão HTTP
        """
        await self.client.aclose()