# CloudWise Payments

## Estado atual

Payments está integrado ao Buyer e ao Seller na AWS. Duas compras de 1 USDC
foram confirmadas, uma automática e outra com aprovação humana, com plano e
comprovante persistidos. As evidências atuais estão em
[technical-validation.md](../docs/technical-validation.md).

## Primeira compra técnica — histórico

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
```

Essa consulta lê o comprovante do protótipo local, não o pedido integrado
na AWS. O fluxo histórico de --pay dependia da role assumida pelo operador;
a trust atual da PaymentRole permite o runtime Lambda. Use o fluxo
autenticado integrado para novas compras.

## Testes financeiros

```bash

docker compose \
  -f compose.yaml \
  -f compose.dynamodb.yaml \
  -f compose.payments.yaml \
  run --rm --no-deps -T testnet-payment \
  python -m unittest discover -s payments/tests -v
```

Foram verificadas as condições permitidas de rede, ativo,
destinatário, preço, validade e limite de orçamento.

## Runtime implantado e limites

- Worker privado: payments/signing_runtime.py e payments/lambda_handler.py.
- Invocação síncrona: access_token, order_id e authorization_id; nenhum preço,
  destinatário, company_id ou digest arbitrário é aceito nesse contrato.
- O worker revalida identidade, tarefa, pedido e autorização persistidos.
- A autorização é consumida atomicamente antes da assinatura KMS.
- O Seller usa payments/signing_client.py e não repete automaticamente após timeout.
- Pedido e tentativa persistidos precedem submissão ao facilitador.
- Confirmação exige evidência independente; registrar hash não libera o plano.

As chaves existentes e a PaymentRole são geridas por payments/infra/kms.yaml;
a Lambda e as permissões de invocação por payments/infra/signing-runtime.yaml.
A PaymentRole é a execution role do worker e restringe assinatura ao ARN
exato dessa função. As chaves são retidas; não criar outras para uma atualização.

A imagem payments/Dockerfile.lambda inclui contracts/ e verifica seu
carregamento no build. Atualizações usam digest ECR imutável e preservam os
parâmetros existentes, especialmente FinancialPolicies.

O MVP usa somente Base Sepolia e USDC de teste. Infraestrutura e custos são
simulados. Recuperação após perda de resposta tem testes automatizados;
a demonstração AWS comprovou confirmação repetida de pedido já entregue,
sem induzir uma perda de confirmação.

## Políticas e autorizações

O motor financeiro e o serviço de autorização estão documentados em
[contrato de autorização](../contracts/payment-authorization-v1.md).

As suítes atuais incluem aprovação humana, alterações de condições,
expiração, limites, idempotência, concorrência e falhas de persistência.
O CI financeiro citado na validação técnica aprovou 130 testes e 28 subtests.
A política deve ser idêntica no Seller e no signer; mudanças exigem nova
versão e preservam o mesmo budget_id para continuar o orçamento existente.
Os gastos confirmados e as reservas não devem ser zerados ao mudar limites.
