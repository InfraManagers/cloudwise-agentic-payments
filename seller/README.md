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
Pedidos foram implementados em memória, com acesso bloqueado até a integração da autenticação. Pagamentos ainda não foram implementados.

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

## Pedidos

- POST /orders: cria um pedido.
- GET /orders/{order_id}: consulta um pedido da empresa autenticada.
- Idempotency-Key é obrigatório na criação.
- Repetir a mesma solicitação com a mesma chave recupera o pedido.
- Reutilizar a chave com dados diferentes retorna 409.
- O pedido preserva as condições da oferta e aguarda autorização.
- Criar um pedido não executa pagamento.

Os endpoints respondem 503 enquanto a autenticação não estiver integrada.
A verificação real de propriedade da tarefa também precisa ser conectada.

Pedidos e chaves de idempotência ficam em memória e são perdidos
ao reiniciar o processo. Essa implementação usa um único processo;
persistência e coordenação entre instâncias serão tratadas depois.

## Testes de pedidos

Execute na raiz do repositório:

```bash
docker compose run --rm --no-deps -T --user root seller \
  sh -c 'pip install --quiet --no-cache-dir -r seller/requirements-dev.txt && python -m unittest discover -s seller/tests -v'

Os testes usam identidades fictícias dentro do processo.
Não habilitam autenticação alternativa na API.
