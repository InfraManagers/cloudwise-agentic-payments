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

## Validação local
- 50 testes passaram em memória e com DynamoDB Local.
- Dois testes da API do Seller passaram.
- A imagem do Seller foi reconstruída com sucesso.
- Os testes HTTP usam um facilitador simulado.

## Integrações pendentes
- Identidade autenticada e vínculo entre usuário, empresa e tarefa.
- Configuração do serviço de checkout no Seller.
- Role de execução exclusiva do componente Payments na AWS.
- Verificação independente da transação antes da entrega.

## Compra técnica em testnet
- Assinatura autorizada com AWS KMS.
- Checkout executado com transferência de 1 USDC na Base Sepolia.
- Transação: `0x7c4c7d3d801a38eb319e55c927b4a6933245a2e47186d7fcaa327330253af2cf`.
- Verificação manual comprovou destinatário, valor e nonce.
- A tentativa permanece pendente no banco até a implementação da confirmação persistida.
