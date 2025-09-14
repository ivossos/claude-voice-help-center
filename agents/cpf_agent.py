from typing import Dict, Optional, Any
from pydantic import BaseModel
import httpx
from loguru import logger

from config import settings

class ClientData(BaseModel):
    cpf: str
    name: Optional[str] = None
    email: Optional[str] = None
    phone: Optional[str] = None
    address: Optional[str] = None
    account_status: Optional[str] = None
    last_interaction: Optional[str] = None

class CPFAgent:
    def __init__(self):
        self.api_url = settings.cpf_api_url
        self.api_key = settings.cpf_api_key
        self.client = httpx.AsyncClient()
    
    async def search_client_by_cpf(self, cpf: str) -> Optional[ClientData]:
        """
        Busca dados do cliente pelo CPF
        """
        try:
            # Remove formatação do CPF
            clean_cpf = cpf.replace(".", "").replace("-", "").replace(" ", "")
            
            if not self._validate_cpf(clean_cpf):
                logger.warning(f"CPF inválido: {cpf}")
                return None
            
            # Se não há API configurada, retorna dados mockados
            if not self.api_url:
                return await self._get_mock_data(clean_cpf)
            
            headers = {"Authorization": f"Bearer {self.api_key}"}
            response = await self.client.get(
                f"{self.api_url}/clients/{clean_cpf}",
                headers=headers
            )
            
            if response.status_code == 200:
                data = response.json()
                return ClientData(**data)
            elif response.status_code == 404:
                logger.info(f"Cliente não encontrado para CPF: {cpf}")
                return None
            else:
                logger.error(f"Erro na API: {response.status_code} - {response.text}")
                return None
                
        except Exception as e:
            logger.error(f"Erro ao buscar cliente: {e}")
            return None
    
    async def update_last_interaction(self, cpf: str, interaction_summary: str) -> bool:
        """
        Atualiza última interação do cliente
        """
        try:
            clean_cpf = cpf.replace(".", "").replace("-", "").replace(" ", "")
            
            if not self.api_url:
                logger.info(f"Mock: Interação atualizada para {cpf}")
                return True
            
            headers = {"Authorization": f"Bearer {self.api_key}"}
            data = {"last_interaction": interaction_summary}
            
            response = await self.client.patch(
                f"{self.api_url}/clients/{clean_cpf}/interaction",
                headers=headers,
                json=data
            )
            
            return response.status_code == 200
            
        except Exception as e:
            logger.error(f"Erro ao atualizar interação: {e}")
            return False
    
    def _validate_cpf(self, cpf: str) -> bool:
        """
        Valida CPF usando algoritmo padrão
        """
        if len(cpf) != 11 or not cpf.isdigit():
            return False
        
        # Verifica se todos os dígitos são iguais
        if cpf == cpf[0] * 11:
            return False
        
        # Validação dos dígitos verificadores
        def calculate_digit(cpf_partial: str) -> str:
            total = sum(int(cpf_partial[i]) * (len(cpf_partial) + 1 - i) for i in range(len(cpf_partial)))
            remainder = total % 11
            return '0' if remainder < 2 else str(11 - remainder)
        
        # Primeiro dígito
        first_digit = calculate_digit(cpf[:9])
        if cpf[9] != first_digit:
            return False
        
        # Segundo dígito
        second_digit = calculate_digit(cpf[:10])
        if cpf[10] != second_digit:
            return False
        
        return True
    
    async def _get_mock_data(self, cpf: str) -> ClientData:
        """
        Retorna dados mockados para desenvolvimento
        """
        mock_clients = {
            "12345678901": ClientData(
                cpf="12345678901",
                name="João Silva",
                email="joao.silva@email.com",
                phone="(11) 99999-9999",
                address="Rua das Flores, 123, São Paulo - SP",
                account_status="ativo",
                last_interaction="Consultou saldo em 2024-01-15"
            ),
            "98765432100": ClientData(
                cpf="98765432100",
                name="Maria Santos",
                email="maria.santos@email.com",
                phone="(21) 88888-8888",
                address="Av. Copacabana, 456, Rio de Janeiro - RJ",
                account_status="bloqueado",
                last_interaction="Solicitou desbloqueio em 2024-01-10"
            )
        }
        
        return mock_clients.get(cpf, ClientData(
            cpf=cpf,
            name="Cliente Não Cadastrado",
            account_status="inexistente"
        ))
    
    async def close(self):
        """
        Fecha conexão HTTP
        """
        await self.client.aclose()