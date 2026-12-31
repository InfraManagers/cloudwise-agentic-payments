# Políticas financeiras e autorizações — v1

## Estado

Implementação validada em testes unitários e com DynamoDB Local.
Integração com autenticação, endpoints e assinatura KMS ainda pendente.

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

Esses métodos ainda não são endpoints públicos.
Política e pedido são carregados pelo backend.
Identidade e aprovação não podem vir livremente do chat.

## Persistência

- MemoryAuthorizationStore: testes unitários.
- DynamoAuthorizationStore: armazenamento persistente.

Nesta versão do MVP, orçamento e histórico de autorizações
ficam em um registro por empresa, com limite de tamanho.

## Pendências

- Conectar a identidade autenticada.
- Implementar consumo atômico da autorização antes da assinatura.
- Registrar confirmação do gasto e reconciliar pagamentos incertos.
- Integrar aprovação ao frontend e operações ao Buyer.

Não conectar validate diretamente ao KMS: a etapa de consumo
precisa impedir reutilização e revogação após início da assinatura.
