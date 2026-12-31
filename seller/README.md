# Cloudwise Seller

API de venda de planos personalizados de adequação AWS.

## Desenvolvimento local

Execute os comandos na raiz do repositório.

Construir e iniciar:

```bash
docker compose up --build -d

Verificar funcionamento:

docker compose ps
curl --fail http://localhost:8000/health

Documentação interativa: http://localhost:8000/docs

Consultar logs:

docker compose logs --tail=100 seller

Parar os containers:

docker compose down

## Estado atual

- API FastAPI executada em Docker.
- Endpoint GET /health.
- Recarregamento automático durante o desenvolvimento.
- Catálogo, pedidos e pagamentos serão implementados nas próximas etapas.

Nenhum pagamento é executado ao iniciar a aplicação.
