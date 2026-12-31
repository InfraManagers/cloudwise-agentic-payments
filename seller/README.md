# CloudWise Seller

API de venda de planos personalizados de adequação AWS.
Configurações e custos de infraestrutura são fictícios.

## Executar localmente

Na raiz do repositório:

```bash
docker compose up --build -d
docker compose ps

Aguarde o container ficar healthy antes de consultar a API.

Documentação interativa: http://localhost:8000/docs

## Endpoints disponíveis

- GET /health: verifica o funcionamento da API.
- GET /offers: lista as três ofertas fictícias.
- GET /offers/{offer_id}: consulta uma oferta.
- Oferta inexistente retorna 404.

## Valores

O custo mensal estimado da infraestrutura usa centavos de real.
O preço do plano usa unidades de USDC de teste.

Por exemplo:

- 72000 centavos = R$ 720 por mês.
- "1000000" unidades = 1 USDC de teste pelo plano.

## Disponibilidade

Sem SELLER_ADDRESS configurado no ambiente do processo,
as ofertas são publicadas como indisponíveis para compra,
com um destinatário ilustrativo.

Configurar um destinatário não substitui autorização financeira.
Pedidos e pagamentos ainda não foram implementados.

## Contratos

As ofertas são validadas na inicialização usando
contracts/offer.schema.json.

Alterações nos contratos exigem reconstruir a imagem Docker.

## Operação

Logs:

docker compose logs --tail=100 seller

Parar:

docker compose down

Nenhum pagamento é executado ao iniciar ou consultar a aplicação.
