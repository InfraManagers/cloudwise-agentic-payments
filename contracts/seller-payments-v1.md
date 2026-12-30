# Contrato de integração — Seller e Payments v1

Status: proposta para revisão da equipe.

## 1. Escopo

O Seller vende planos personalizados de adequação de hospedagem AWS.

O catálogo e os custos mensais de infraestrutura são fictícios.
O pagamento usa x402 v2, esquema exact, na Base Sepolia,
com USDC de teste.

O preço do plano é separado do custo mensal estimado da infraestrutura.
A compra não altera recursos reais na conta AWS do cliente.

## 2. Convenções

- API com JSON e campos em inglês.
- Identificadores são textos opacos gerados pelo backend.
- Datas usam ISO 8601 em UTC.
- Valores BRL usam centavos inteiros.
- Valores USDC usam unidades inteiras, serializadas como texto.
- USDC possui seis casas decimais: "1000000" representa 1 USDC.
- Valores financeiros não usam ponto flutuante.
- Rede: eip155:84532.
- Ativo permitido: contrato USDC de teste configurado no backend.
- Destinatário: carteira do Seller configurada e permitida pelo backend.
- Credenciais e assinaturas de pagamento não integram respostas de negócio.

## 3. Oferta — Offer

Campos:

- offer_id: identificador da oferta.
- version: versão das condições comerciais.
- title: nome do plano.
- provider: AWS.
- category: hosting.
- service: serviço de destino.
- target_configuration: vCPUs, memória e armazenamento.
- requirements: requisitos e condições de compatibilidade.
- estimated_monthly_cost_brl_cents: custo mensal simulado.
- payment_terms: rede, ativo, valor em unidades e destinatário.
- available: disponibilidade para novas compras.
- delivery_description: conteúdo entregue após o pagamento.

O Buyer consulta gratuitamente as condições necessárias para comparar ofertas.
Uma oferta não garante compatibilidade com qualquer aplicação.
Alterações comerciais geram uma nova versão.

## 4. Entrada para criação do pedido

O Buyer envia:

- task_id: tarefa à qual a compra pertence.
- offer_id: oferta selecionada.
- offer_version: versão que o Buyer avaliou.
- resource_id: recurso analisado.
- assessment: dados estruturados necessários para personalizar o plano.

assessment contém:

- current_configuration: configuração atual.
- current_monthly_cost_brl_cents: custo mensal atual informado.
- minimum_requirements: necessidades mínimas.
- utilization: indicadores e período analisado.
- constraints: restrições técnicas.

Esses dados são validados pelo backend.
Dados do cliente não podem definir preço ou destinatário do pagamento.
Informações insuficientes ou incompatíveis impedem a criação de um
pedido comprável e retornam um erro explicativo.

A requisição inclui o cabeçalho Idempotency-Key.
A chave é vinculada à empresa e à operação.
Repetir a chave com o mesmo conteúdo recupera o pedido existente.
Reutilizá-la com conteúdo diferente retorna conflito.

## 5. Pedido — Order

O Seller registra:

- order_id.
- company_id.
- user_id.
- task_id.
- resource_id.
- assessment.
- offer_snapshot: cópia da oferta e das condições comerciais.
- status.
- created_at.
- expires_at.
- payment_id, quando existir.
- delivery_id, quando existir.

company_id e user_id vêm do contexto autenticado validado.
Não são aceitos como prova de identidade no corpo da requisição.

Estados:

- awaiting_authorization: aguardando autorização financeira.
- awaiting_payment: autorização válida, aguardando pagamento.
- payment_pending: tentativa financeira em andamento ou incerta.
- paid: pagamento confirmado e validado.
- fulfilled: entrega persistida e disponível.
- expired: prazo encerrado antes de iniciar uma tentativa financeira.

A validade da oferta é verificada antes de iniciar o pagamento.
Um pagamento pendente não é descartado por expiração do pedido.
Pagamento confirmado sem entrega deve permitir recuperação da entrega.

## 6. Autorização — Authorization

Payments registra e verifica:

- authorization_id.
- company_id.
- user_id ou responsável pela autorização.
- order_id.
- ação e oferta autorizadas.
- rede, ativo e destinatário permitidos.
- valor autorizado.
- validade.
- referência à versão da política financeira.
- aprovação humana, quando necessária.

O sistema verifica limite por compra, orçamento disponível e reservas
pendentes antes de permitir a assinatura.

Alterações relevantes nas condições exigem nova validação.
Chat e argumentos do LLM não podem ampliar permissões.
Uma solicitação de aprovação não equivale a uma aprovação concedida.

Este registro interno não constitui, por si só, implementação de AP2.

## 7. Pagamento — Payment

Payments registra:

- payment_id.
- order_id.
- company_id.
- authorization_id.
- network.
- asset.
- amount_units.
- recipient.
- status.
- referência persistente da tentativa financeira.
- transaction_hash, quando conhecido.
- created_at.
- confirmed_at, quando confirmado.

Estados:

- pending: tentativa iniciada, ainda sem conclusão segura.
- confirmed: transferência esperada confirmada e validada.
- failed: falha definitiva verificada.

Timeout ou perda de resposta não comprovam falha definitiva.
Antes de nova tentativa, o sistema reconcilia a tentativa existente.
A idempotência do pedido não substitui a reconciliação financeira.

A implementação x402 deverá vincular a tentativa ao pedido e impedir
que o mesmo pagamento libere pedidos diferentes.
Apenas conferir valor e destinatário não estabelece esse vínculo.

## 8. Entrega — Delivery

Após validar o pagamento contra o pedido, o Seller persiste:

- delivery_id.
- order_id.
- company_id.
- resource_id.
- configuração anterior.
- configuração recomendada.
- custo atual e custo mensal estimado.
- economia mensal potencial.
- premissas e restrições.
- validações necessárias.
- procedimentos propostos e orientação de reversão.
- generated_at.

O Buyer usa a entrega para concluir a tarefa e apresentar o resultado.
A economia é estimada com dados simulados.

Recuperar uma entrega existente não gera outro pagamento
nem cria outra entrega para o mesmo pedido.

## 9. Comprovante

O comprovante vincula:

- tarefa.
- pedido e versão da oferta.
- autorização.
- pagamento.
- rede, ativo, valor e destinatário.
- transaction_hash e referência ao explorador.
- entrega, quando disponível.

Confirmação financeira e entrega são eventos distintos.
Os registros permitem identificar pagamento confirmado sem entrega.

## 10. Superfície inicial da API

Catálogo:

- GET /offers
- GET /offers/{offer_id}

Pedidos:

- POST /orders
- GET /orders/{order_id}

Entrega e comprovante:

- GET /orders/{order_id}/delivery
- GET /orders/{order_id}/receipt

Criar um pedido não executa automaticamente um pagamento.

Rotas de pagamento e aprovação serão especificadas ao integrar
o fluxo x402 e a autenticação.

Respostas previstas:

- 401: identidade ausente ou inválida.
- 404: recurso inexistente ou não acessível à empresa.
- 409: conflito de versão, estado ou chave de idempotência.
- 422: entrada inválida, insuficiente ou incompatível.
- 503: dependência indisponível.

A recuperação da entrega exige pedido pago e acesso autorizado.
O desafio HTTP 402 será definido na rota de compra do fluxo x402.

## 11. Identidade e isolamento

O backend valida a identidade autenticada.
O vínculo entre usuário e empresa é obtido de uma fonte confiável.
Não confiar em company_id informado livremente pelo cliente.

Acesso a pedidos, entregas e comprovantes é limitado à empresa autorizada.
O mecanismo de autenticação entre Buyer e Seller ainda será alinhado.

## 12. Pendências de integração

Alinhar com Heleno:

- Claims ou consulta usados para identificar empresa e usuário.
- Autenticação das chamadas internas Buyer → Seller e Payments.
- Endpoint e sequência exatos do checkout x402.
- Persistência e recursos AWS.
- Forma segura de solicitar assinatura ao módulo Payments.

Alinhar com Paulo:

- Campos exibidos na comparação e no resultado.
- Tela de aprovação humana.
- Exibição dos estados pendentes e do comprovante.

Limites, preços e margens de capacidade serão definidos no catálogo
e nas políticas de demonstração.

## 13. Esquemas concretos

- offer.schema.json: estrutura de uma oferta.
- transaction.schema.json: definições compartilhadas em $defs:
  Configuration, Assessment, OrderRequest, PaymentTerms, Order,
  Authorization, Payment, Delivery e Receipt.
- examples/offer.json: oferta fictícia indisponível.
- examples/order-request.json: solicitação fictícia de pedido.

O cabeçalho Idempotency-Key é obrigatório em POST /orders.
Deve conter de 1 a 128 caracteres entre letras, números,
hífen, ponto, sublinhado e dois-pontos.
Ele não faz parte do corpo JSON.

O corpo de criação do pedido não aceita company_id, user_id,
preço ou destinatário. A identidade vem do contexto autenticado;
as condições comerciais vêm da oferta validada pelo backend.

Os exemplos documentam formatos. Não comprovam disponibilidade
de uma oferta nem concedem autorização de compra.

## 14. Regras de aplicação

Além da validação dos esquemas, o código deverá verificar:

- Identidade, vínculo com a empresa e propriedade da tarefa.
- Disponibilidade e versão da oferta.
- Compatibilidade técnica e suficiência dos dados.
- Consistência dos indicadores e do período analisado.
- Margens de capacidade definidas nas regras de comparação.
- Validade da autorização e versão da política.
- Orçamento disponível, incluindo reservas pendentes.
- Aprovação humana quando exigida.
- Correspondência das condições entre pedido, autorização e pagamento.
- Vínculo exclusivo da tentativa financeira ao pedido.
- Transições válidas de estado.
- Evidência financeira antes de marcar pagamento como confirmado.
- Cálculos de economia e conteúdo da entrega.
- Isolamento das consultas por empresa.

Assinaturas, tokens e payloads sensíveis não fazem parte
dos registros públicos definidos nestes contratos.

Dados internos necessários à reconciliação serão definidos
na implementação e terão acesso restrito.

Os endpoints de aprovação e checkout, o mecanismo de autenticação
entre serviços e a identificação confiável da empresa
continuam pendentes de alinhamento com Heleno.
