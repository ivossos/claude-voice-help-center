from typing import Dict, Any, Optional
import httpx
from loguru import logger
from config import settings

class APIClient:
    def __init__(self):
        self.client = httpx.AsyncClient(timeout=30.0)
    
    async def get(
        self,
        url: str,
        headers: Optional[Dict[str, str]] = None,
        params: Optional[Dict[str, Any]] = None
    ) -> Optional[Dict[str, Any]]:
        """
        Realiza requisição GET
        """
        try:
            response = await self.client.get(url, headers=headers, params=params)
            response.raise_for_status()
            return response.json()
        except httpx.HTTPStatusError as e:
            logger.error(f"HTTP error {e.response.status_code} for {url}: {e.response.text}")
            return None
        except Exception as e:
            logger.error(f"Error making GET request to {url}: {e}")
            return None
    
    async def post(
        self,
        url: str,
        data: Optional[Dict[str, Any]] = None,
        headers: Optional[Dict[str, str]] = None
    ) -> Optional[Dict[str, Any]]:
        """
        Realiza requisição POST
        """
        try:
            response = await self.client.post(url, json=data, headers=headers)
            response.raise_for_status()
            return response.json()
        except httpx.HTTPStatusError as e:
            logger.error(f"HTTP error {e.response.status_code} for {url}: {e.response.text}")
            return None
        except Exception as e:
            logger.error(f"Error making POST request to {url}: {e}")
            return None
    
    async def patch(
        self,
        url: str,
        data: Optional[Dict[str, Any]] = None,
        headers: Optional[Dict[str, str]] = None
    ) -> Optional[Dict[str, Any]]:
        """
        Realiza requisição PATCH
        """
        try:
            response = await self.client.patch(url, json=data, headers=headers)
            response.raise_for_status()
            return response.json()
        except httpx.HTTPStatusError as e:
            logger.error(f"HTTP error {e.response.status_code} for {url}: {e.response.text}")
            return None
        except Exception as e:
            logger.error(f"Error making PATCH request to {url}: {e}")
            return None
    
    async def delete(
        self,
        url: str,
        headers: Optional[Dict[str, str]] = None
    ) -> bool:
        """
        Realiza requisição DELETE
        """
        try:
            response = await self.client.delete(url, headers=headers)
            response.raise_for_status()
            return True
        except httpx.HTTPStatusError as e:
            logger.error(f"HTTP error {e.response.status_code} for {url}: {e.response.text}")
            return False
        except Exception as e:
            logger.error(f"Error making DELETE request to {url}: {e}")
            return False
    
    async def close(self):
        """
        Fecha conexão HTTP
        """
        await self.client.aclose()

class ExternalAPIIntegration:
    def __init__(self):
        self.api_client = APIClient()
    
    async def validate_cpf_external(self, cpf: str) -> Optional[Dict[str, Any]]:
        """
        Valida CPF em serviço externo (Receita Federal, SPC, etc.)
        """
        try:
            # Exemplo de integração com API externa de CPF
            url = "https://api.receita.ws/v1/cpf/" + cpf.replace(".", "").replace("-", "")
            
            # Headers podem incluir autenticação
            headers = {
                "User-Agent": "CallCenter/1.0"
            }
            
            result = await self.api_client.get(url, headers=headers)
            
            if result and result.get("status") == "OK":
                return {
                    "valid": True,
                    "name": result.get("name"),
                    "birth_date": result.get("birth_date"),
                    "status": result.get("status")
                }
            
            return {"valid": False, "error": "CPF inválido ou não encontrado"}
            
        except Exception as e:
            logger.error(f"Erro ao validar CPF externamente: {e}")
            return {"valid": False, "error": str(e)}
    
    async def send_sms(self, phone: str, message: str) -> bool:
        """
        Envia SMS através de provedor externo
        """
        try:
            # Exemplo de integração com provedor de SMS
            url = "https://api.sms-provider.com/v1/send"
            
            headers = {
                "Authorization": f"Bearer {settings.sms_api_key}",
                "Content-Type": "application/json"
            }
            
            data = {
                "to": phone,
                "message": message,
                "from": "CallCenter"
            }
            
            result = await self.api_client.post(url, data=data, headers=headers)
            
            return result is not None and result.get("status") == "sent"
            
        except Exception as e:
            logger.error(f"Erro ao enviar SMS: {e}")
            return False
    
    async def send_email(self, email: str, subject: str, body: str) -> bool:
        """
        Envia email através de provedor externo
        """
        try:
            # Exemplo de integração com provedor de email
            url = "https://api.email-provider.com/v1/send"
            
            headers = {
                "Authorization": f"Bearer {settings.email_api_key}",
                "Content-Type": "application/json"
            }
            
            data = {
                "to": email,
                "subject": subject,
                "html": body,
                "from": "noreply@callcenter.com"
            }
            
            result = await self.api_client.post(url, data=data, headers=headers)
            
            return result is not None and result.get("status") == "sent"
            
        except Exception as e:
            logger.error(f"Erro ao enviar email: {e}")
            return False
    
    async def check_system_status(self, system_name: str) -> Dict[str, Any]:
        """
        Verifica status de sistemas internos
        """
        try:
            # Exemplo de verificação de status de sistema
            url = f"https://status.internal.com/api/{system_name}"
            
            headers = {
                "Authorization": f"Bearer {settings.internal_api_key}"
            }
            
            result = await self.api_client.get(url, headers=headers)
            
            if result:
                return {
                    "system": system_name,
                    "status": result.get("status", "unknown"),
                    "uptime": result.get("uptime", "N/A"),
                    "last_check": result.get("last_check", "N/A")
                }
            
            return {"system": system_name, "status": "unreachable"}
            
        except Exception as e:
            logger.error(f"Erro ao verificar status do sistema {system_name}: {e}")
            return {"system": system_name, "status": "error", "error": str(e)}
    
    async def escalate_to_supervisor(self, ticket_id: str, reason: str) -> bool:
        """
        Escala ticket para supervisor
        """
        try:
            url = f"https://api.ticketing.com/v1/tickets/{ticket_id}/escalate"
            
            headers = {
                "Authorization": f"Bearer {settings.ticketing_api_key}",
                "Content-Type": "application/json"
            }
            
            data = {
                "reason": reason,
                "escalation_level": "supervisor",
                "priority": "high"
            }
            
            result = await self.api_client.post(url, data=data, headers=headers)
            
            return result is not None and result.get("status") == "escalated"
            
        except Exception as e:
            logger.error(f"Erro ao escalar ticket: {e}")
            return False
    
    async def get_knowledge_base_article(self, query: str) -> Optional[Dict[str, Any]]:
        """
        Busca artigo na base de conhecimento
        """
        try:
            url = "https://api.knowledge-base.com/v1/search"
            
            headers = {
                "Authorization": f"Bearer {settings.kb_api_key}",
                "Content-Type": "application/json"
            }
            
            params = {
                "q": query,
                "limit": 1,
                "type": "article"
            }
            
            result = await self.api_client.get(url, headers=headers, params=params)
            
            if result and result.get("results"):
                article = result["results"][0]
                return {
                    "title": article.get("title"),
                    "content": article.get("content"),
                    "url": article.get("url"),
                    "score": article.get("score")
                }
            
            return None
            
        except Exception as e:
            logger.error(f"Erro ao buscar na base de conhecimento: {e}")
            return None
    
    async def close(self):
        """
        Fecha conexões
        """
        await self.api_client.close()