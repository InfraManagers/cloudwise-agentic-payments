# Assinatura autorizada e checkout x402

## Assinatura
- Payments valida a autorização e as condições do pedido.
- A autorização é consumida atomicamente antes da assinatura.
- A reserva de orçamento permanece durante o pagamento.
- Uma autorização consumida não permite uma segunda operação.

## Checkout
- GET /orders/{order_id}/checkout retorna HTTP 402 com as condições.
- O cliente apresenta PAYMENT-SIGNATURE com a autorização x402.
- O Seller confere as condições e a transferência vinculada ao pedido.
- A tentativa é persistida antes do envio ao facilitador.
- Repetições recuperam a tentativa existente sem novo envio.
- GET /orders/{order_id}/payment permite consultar a tentativa.

## Resultado incerto
Timeout ou perda de resposta mantém o pagamento pendente.
A tentativa exige reconciliação antes de qualquer nova cobrança.
Registrar um hash não confirma o pagamento nem libera a entrega.

## Validação histórica local
- 50 testes passaram em memória e com DynamoDB Local.
- Dois testes da API do Seller passaram.
- A imagem do Seller foi reconstruída com sucesso.
- Os testes HTTP usam um facilitador simulado.

## Integração atual na AWS

Identidade Cognito e propriedade de empresa/tarefa estão conectadas. Seller
invoca o signer privado, que usa uma role de execução exclusiva e revalida
os registros persistidos. POST /orders/{order_id}/execute orquestra o fluxo.
A rota GET /orders/{order_id}/checkout exige authorization_id na query.

POST /orders/{order_id}/confirm faz a verificação independente antes da
entrega. GET /orders/{order_id}/result, /plan, /receipt e /audit recuperam o
resultado persistido sem novo pagamento. Duas compras integradas estão
registradas em [technical-validation.md](../docs/technical-validation.md).

Confirmar novamente um pedido entregue foi demonstrado na AWS. Perda de
resposta, reconciliação por nonce e concorrência são cobertas por testes
automatizados; não foi induzida perda de confirmação na demonstração AWS.

## Compra técnica em testnet — histórico
- Assinatura autorizada com AWS KMS.
- Checkout executado com transferência de 1 USDC na Base Sepolia.
- Transação: `0x7c4c7d3d801a38eb319e55c927b4a6933245a2e47186d7fcaa327330253af2cf`.
- Verificação manual comprovou destinatário, valor e nonce.
- Esse ensaio de 31/12 foi posteriormente confirmado e recuperado pelo
  fluxo de fulfillment persistente. A referência acima é do ensaio técnico,
  distinta das duas compras integradas documentadas em 02/01.
