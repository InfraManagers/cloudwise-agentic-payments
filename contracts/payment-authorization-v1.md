# Políticas financeiras e autorizações — v1

## Estado

Implementação integrada com Cognito, endpoints autenticados e signer KMS
privado. Compras automática e com aprovação humana foram validadas na AWS;
cenários negativos e de concorrência também possuem testes automatizados.

## Regras financeiras

O backend verifica:
- Usuário proprietário da empresa e acesso à tarefa.
- Oferta e ação permitidas.
- Rede, ativo e destinatário permitidos.
- Validade do pedido e da política.
- Limite absoluto por compra.
- Limite para compra automática.
- Orçamento disponível, descontando gastos e reservas.

Valores de pagamento usam unidades inteiras de USDC de teste.
Custos estimados de infraestrutura em reais são separados.

## Decisões

- blocked: compra rejeitada.
- approval_required: exige aprovação humana.
- eligible: pode avançar para emissão da autorização.

A avaliação de elegibilidade não executa assinatura ou pagamento.

## Autorizações

Uma autorização fica vinculada ao pedido, à oferta, ao valor,
ao destinatário, à rede, ao ativo, à validade e à política.

Alterações no pedido ou na política invalidam a autorização anterior.
Para emitir outra, revogar a anterior quando isso for permitido.

Autorizações valem por até 15 minutos, limitadas também
pela validade do pedido e da política.

## Aprovação e orçamento

- Compra automática elegível: aprova e reserva o valor.
- Compra com aprovação humana: aguarda sem reservar.
- Aprovação do proprietário: revalida as regras e reserva o valor.
- Repetir emissão ou aprovação não duplica a reserva.
- Aprovação humana não ignora limite absoluto ou falta de orçamento.
- Atualizar a política exige nova versão e preserva valores comprometidos.

Orçamento e autorizações são gravados juntos, com controle de versão,
para impedir que compras concorrentes usem o mesmo saldo disponível.

## Operações internas

AuthorizationService:
- configure: instala a política obtida da fonte confiável do backend.
- issue: emite ou recupera a autorização de um pedido.
- approve: registra aprovação humana e reserva o valor.
- validate: revalida a autorização, sem consumi-la.
- revoke: revoga e libera reserva ainda não consumida.
- budget: consulta os valores do orçamento.

Essas operações são expostas por rotas autenticadas do Seller:
POST /financial/budget/configure, GET /financial/budget,
POST /orders/{order_id}/authorization e
POST /authorizations/{authorization_id}/approve ou /revoke.
Política e pedido são carregados pelo backend.
Identidade e aprovação não podem vir livremente do chat.

## Persistência

- MemoryAuthorizationStore: testes unitários.
- DynamoAuthorizationStore: armazenamento persistente.

Nesta versão do MVP, orçamento e histórico de autorizações
ficam em um registro por empresa, com limite de tamanho.

## Consumo, confirmação e recuperação

SigningAuthorizationService reivindica a autorização atomicamente antes da
assinatura. Uma autorização consumida não pode ser revogada ou reutilizada
para uma segunda assinatura. A reserva permanece até confirmação segura.
FulfillmentStore confirma gasto, pedido, pagamento, plano e comprovante de
forma atômica. Tentativas incertas exigem reconciliação, não nova cobrança.

FinancialPolicyProvider obtém a configuração controlada pelo operador de
CLOUDWISE_FINANCIAL_POLICIES. Ela deve ser idêntica no Seller e no signer.
A atualização do parâmetro de ambiente preserva o orçamento; a operação
configure autenticada instala a nova versão no estado persistido. Buyer
executa essa configuração antes de preparar a contratação.

O consumo e a assinatura estão conectados por create_checkout_payload e
AuthorizedKmsSigner. validate isoladamente não consome autorização nem
concede permissão para assinar. As evidências e os limites dos testes estão
em [technical-validation.md](../docs/technical-validation.md).
