# Call Center POC - OpenAI Real Time API + AI Agents

Sistema de call center inteligente que utiliza OpenAI Real Time API para processamento de voz e AI Agents especializados para executar ações.

## 🚀 Funcionalidades

- **Processamento de voz em tempo real** via OpenAI Real Time API
- **AI Agents especializados** para diferentes tipos de problemas
- **Classificação automática** de problemas e intenções
- **Integração com APIs externas** para busca de dados e criação de tickets
- **Transferência inteligente** para atendentes humanos quando necessário
- **Interface web** para testes

## 📁 Estrutura do Projeto

```
claude-voice-help-center/
├── main.py                     # Servidor principal FastAPI
├── realtime_handler.py         # Interface com OpenAI Real Time API
├── agent_orchestrator.py       # Coordenador dos agents
├── config.py                   # Configurações e variáveis
├── requirements.txt            # Dependências Python
├── .env.example               # Exemplo de variáveis de ambiente
├── agents/
│   ├── __init__.py
│   ├── cpf_agent.py           # Agent para busca de dados do cliente
│   ├── ticket_agent.py        # Agent para gerenciamento de tickets
│   └── problem_classifier.py  # Classificador de problemas
└── integrations/
    ├── __init__.py
    └── api_client.py          # Cliente para APIs externas
```

## 🛠️ Instalação

1. **Clone o repositório** (ou use os arquivos criados)

2. **Instale as dependências:**
   ```bash
   pip install -r requirements.txt
   ```

3. **Configure as variáveis de ambiente:**
   ```bash
   cp .env.example .env
   # Edite o arquivo .env com suas chaves de API
   ```

4. **Configure sua chave da OpenAI:**
   - Obtenha acesso à OpenAI Real Time API
   - Adicione sua chave no arquivo `.env`:
     ```
     OPENAI_API_KEY=sk-your-key-here
     ```

## 🚦 Como Executar

1. **Inicie o servidor:**
   ```bash
   python main.py  # Por padrão roda em http://localhost:8000
   ```

2. **Acesse a interface de teste:**
   - Abra `http://localhost:8000/test` no navegador (ou substitua `localhost:8000` se usar outra porta em `.env`)
   - Teste a funcionalidade via WebSocket

3. **Endpoints disponíveis:**
   - `GET /` - Informações da API
   - `GET /health` - Health check
   - `GET /sessions` - Lista sessões ativas
   - `GET /test` - Interface de teste
   - `WebSocket /ws/{session_id}` - Conexão principal

## 🔄 Fluxo de Atendimento

1. **Cliente conecta** via WebSocket
2. **OpenAI Real Time API** processa voz em tempo real
3. **Problem Classifier** identifica tipo de problema e intenção
4. **Agent Orchestrator** coordena agents especializados:
   - **CPF Agent**: Busca dados do cliente
   - **Ticket Agent**: Cria e gerencia tickets
   - **API Integrations**: Conecta com sistemas externos
5. **Resposta inteligente** é gerada e enviada ao cliente
6. **Transferência para humano** se necessário

## 🧠 AI Agents

### CPF Agent (`agents/cpf_agent.py`)
- Busca dados do cliente por CPF
- Valida CPFs usando algoritmo padrão
- Atualiza histórico de interações
- Dados mockados para desenvolvimento

### Ticket Agent (`agents/ticket_agent.py`)
- Cria tickets automaticamente
- Classifica prioridade e categoria
- Busca histórico de tickets do cliente
- Atualiza status dos tickets

### Problem Classifier (`agents/problem_classifier.py`)
- Classifica problemas em categorias
- Identifica intenções do cliente
- Extrai entidades (CPF, telefone, email)
- Determina urgência e necessidade de transferência

## 🔧 Configurações

### Principais configurações em `config.py`:

```python
# OpenAI
openai_model = "gpt-5"
voice = "alloy"  # alloy, echo, fable, onyx, nova, shimmer

# Servidor  
host = "0.0.0.0"
port = 8000

# Transferência para humano
transfer_to_human_threshold = 0.3
```

## 🔌 Integrações Externas

O sistema está preparado para integrar com:

- **APIs de CPF** (Receita Federal, SPC, etc.)
- **Sistemas de Ticketing** (Zendesk, ServiceNow, etc.)
- **Provedores de SMS** (Twilio, AWS SNS, etc.)
- **Provedores de Email** (SendGrid, AWS SES, etc.)
- **Base de Conhecimento** (Confluence, Notion, etc.)

## 🧪 Testes

### Via Interface Web:
1. Acesse `http://localhost:8000/test`
2. Clique em "Conectar"
3. Digite mensagens como:
   - "Meu CPF é 123.456.789-01, não consigo fazer login"
   - "Quero consultar meu saldo"
   - "Preciso falar com um atendente"

### Via WebSocket diretamente:
```javascript
const ws = new WebSocket('ws://localhost:8000/ws/test-session');

// Enviar texto
ws.send(JSON.stringify({
    type: 'text',
    content: 'Olá, preciso de ajuda'
}));
```

## 📊 Monitoramento

- **Health Check**: `GET /health`
- **Sessões Ativas**: `GET /sessions`
- **Logs estruturados** via Loguru

## 🚀 Próximos Passos

Para produção, considere:

1. **Autenticação e autorização**
2. **Rate limiting**
3. **Persistência em banco de dados**
4. **Métricas e monitoring**
5. **Load balancing**
6. **Processamento de áudio aprimorado**
7. **Integração com CRM existente**

## 🤝 Como Contribuir

1. Fork o projeto
2. Crie uma branch para sua feature
3. Commit suas mudanças
4. Push para a branch
5. Abra um Pull Request

## 📝 Licença

Este é um projeto de demonstração/POC.