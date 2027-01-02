# CloudWise Seller

API de venda de planos personalizados de adequação AWS.
Configurações e custos de infraestrutura são fictícios.

## Executar localmente

Na raiz do repositório:

```bash
docker compose -f compose.yaml -f compose.dynamodb.yaml up --build -d
docker compose ps
```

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
Pedidos, autorizações, pagamentos, planos e comprovantes são persistidos no
DynamoDB. A aplicação integrada valida o JWT Cognito, a empresa e a tarefa.
O checkout x402 e a confirmação independente estão implementados e validados
na AWS. O Seller delega a assinatura para a Lambda privada de Payments.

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

Os endpoints protegidos exigem um token Cognito válido e propriedade da
empresa e da tarefa. Dependências ou configurações indisponíveis podem
retornar 503; autenticação e propriedade já estão integradas.

Na aplicação, pedidos e chaves de idempotência ficam no DynamoDB.
A gravação dos dois registros ocorre em uma transação.
O repositório em memória é usado pelos testes unitários.

## Testes de pedidos

Execute na raiz do repositório:

```bash
docker compose -f compose.yaml -f compose.dynamodb.yaml run --rm --no-deps -T --user root seller \
  sh -c 'pip install --quiet --no-cache-dir -r seller/requirements-dev.txt && python -m pytest seller/tests payments/tests -q'
```

Os testes usam identidades fictícias dentro do processo.
Não habilitam autenticação alternativa na API.

## Persistência local

O desenvolvimento usa DynamoDB Local no Docker.
A tabela cloudwise-orders deve ser criada antes de usar os pedidos.

O banco mantém os dados no volume dynamodb-data.
Remover esse volume apaga os dados locais.

A configuração local usa credenciais fictícias.
Na AWS, tabelas e permissões estão provisionadas por infraestrutura como
código, com roles distintas para Buyer, Seller e signer. As identidades dos
testes são fixtures; a API não aceita identidades fictícias como autenticação.

Validações realizadas:
- Recuperação do pedido por outra instância do serviço.
- Recuperação após reiniciar banco e Seller.
- Preservação da chave de idempotência após reinício.
- Rejeição de chave reutilizada com dados diferentes.
- Isolamento entre empresas.
- Testes da API continuam passando.

O deploy e a autenticação real foram validados em 02/01/2027. Consulte
[as evidências e limitações](../docs/technical-validation.md).

## Pagamento, entrega e recuperação

- POST /financial/budget/configure e GET /financial/budget.
- POST /orders/{order_id}/authorization.
- POST /authorizations/{authorization_id}/approve e /revoke.
- GET /orders/{order_id}/checkout?authorization_id=...: desafio x402 HTTP 402.
- POST /orders/{order_id}/execute: execução autorizada com assinatura remota.
- GET /orders/{order_id}/payment: consulta sem iniciar outro pagamento.
- POST /orders/{order_id}/confirm: verificação independente antes da entrega.
- GET /orders/{order_id}/result, /plan, /receipt e /audit: recuperação persistida.

SELLER_ADDRESS deve corresponder à constante SELLER de payments/signature.py.
CLOUDWISE_FINANCIAL_POLICIES deve ser idêntica à configuração do signer.
PAYMENTS_SIGNING_FUNCTION_ARN identifica a Lambda privada; o Seller não assina
diretamente no KMS. BASE_SEPOLIA_RPC_URL configura a consulta independente.

O Compose acima inicia o ambiente local; a configuração de Cognito, tabelas
e variáveis da aplicação deve ser fornecida ao processo antes do uso autenticado.
O fluxo de testes não inicia compras reais.
