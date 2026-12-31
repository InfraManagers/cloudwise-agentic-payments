# CloudWise Payments

## Primeira compra técnica

Em 30/12/2026, foi executada uma compra de plano de adequação EC2
por 1 USDC de teste, usando x402 v2 na Base Sepolia.

A assinatura foi realizada com a chave do Buyer protegida pelo AWS KMS.
O backend verificou a transferência e o uso da autorização na rede.
Pedido, tentativa, entrega e comprovante foram persistidos no DynamoDB Local.

A evidência está em first-purchase-receipt.json.
Ela contém dados fictícios e referências públicas, sem chaves privadas
ou assinaturas de pagamento.

## Consultar o resultado

Na raiz do repositório:

```bash
docker compose \
  -f compose.yaml \
  -f compose.dynamodb.yaml \
  -f compose.payments.yaml \
  run --rm --no-deps -T testnet-payment \
  python -m payments.first_purchase --status

## Testes financeiros

docker compose \
  -f compose.yaml \
  -f compose.dynamodb.yaml \
  -f compose.payments.yaml \
  run --rm --no-deps -T testnet-payment \
  python -m unittest discover -s payments/tests -v

Foram verificadas as condições permitidas de rede, ativo,
destinatário, preço, validade e limite de orçamento.

## Limitações atuais

- Execução técnica pelo terminal, com aprovação explícita via --pay.
- Checkout técnico executado dentro do container.
- Persistência no DynamoDB Local.
- Integração com Buyer, frontend e autenticação real pendente.
- Deploy completo da aplicação na AWS pendente.
- Cenário de perda de confirmação ainda precisa de demonstração específica.

As chaves KMS e a role estão provisionadas na AWS pelo template
infra/kms.yaml. As chaves são retidas ao excluir a stack
e continuam sujeitas à cobrança enquanto aplicável.

## Políticas e autorizações

O motor financeiro e o serviço de autorização estão documentados em
[contrato de autorização](../contracts/payment-authorization-v1.md).

Validação após integração da main:
- 24 testes passando em memória.
- Os mesmos 24 testes passando com DynamoDB Local.
- Inclui aprovação humana, invalidação por alterações,
  expiração, idempotência e concorrência de orçamento.

Esses módulos ainda não estão conectados ao assinador KMS
nem aos endpoints autenticados da aplicação.
