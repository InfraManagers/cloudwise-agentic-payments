# Contrato de integração — Seller e Payments v1

Status: contrato implementado na integração validada na AWS em 02/01/2027.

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
- Datas usam ISO 8601 com fuso horário; registros gerados pelo backend usam UTC.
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

A implementação x402 vincula a tentativa ao pedido e impede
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

## 10. Superfície implementada da API do Seller

Catálogo público:

- GET /health
- GET /offers
- GET /offers/{offer_id}

Operações autenticadas:

- POST /orders e GET /orders/{order_id}
- POST /financial/budget/configure e GET /financial/budget
- POST /orders/{order_id}/authorization
- POST /authorizations/{authorization_id}/approve e /revoke
- GET /orders/{order_id}/checkout?authorization_id=...
- POST /orders/{order_id}/execute
- GET /orders/{order_id}/payment
- POST /orders/{order_id}/confirm
- GET /orders/{order_id}/result, /plan, /receipt e /audit

A entrega é consultada por /plan; /result reúne os registros persistidos.
Criar ou consultar um pedido não executa automaticamente um pagamento.
O checkout sem PAYMENT-SIGNATURE retorna HTTP 402 com os requisitos x402.
Registrar um hash não confirma o pagamento nem libera a entrega.

Respostas incluem 401 para identidade inválida, 404 para recurso inexistente
ou não acessível, 409 para conflitos de estado/condições, 422 para entrada
inválida e 503 para dependência indisponível. Pagamento pendente retorna 202;
o resultado confirmado pode retornar 200.

## 11. Identidade e isolamento

O backend valida a identidade autenticada.
O vínculo entre usuário e empresa é obtido de uma fonte confiável.
Não confiar em company_id informado livremente pelo cliente.

Acesso a pedidos, entregas e comprovantes é limitado à empresa autorizada.
Buyer encaminha o access token Cognito ao Seller no cabeçalho Authorization.
Seller e signer revalidam a identidade e resolvem propriedade nos registros
confiáveis. A chamada ao signer é privada, autorizada por IAM, e carrega
somente access_token, order_id e authorization_id.

## 12. Integração e configuração

A integração usa Cognito para identidade, DynamoDB para propriedade e estado,
HTTP autenticado entre Buyer e Seller, e Lambda InvokeFunction privado para
a assinatura. O frontend apresenta aprovação, estado e comprovante.

Rede, ativo e destinatário permitidos são fixados pelo backend do MVP. A
política financeira por empresa é provisionada pelo operador e deve ser
idêntica no Seller e no signer. O catálogo usa SELLER_ADDRESS correspondente
à carteira autorizada. Preços de infraestrutura permanecem simulados.

Evidências, testes automatizados e limitações da demonstração estão em
[technical-validation.md](../docs/technical-validation.md).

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

Além da validação dos esquemas, a implementação verifica:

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

Dados internos de reconciliação são persistidos com acesso restrito
e não integram os registros públicos de negócio.

Os endpoints, o transporte autenticado e a identificação confiável da empresa
estão implementados. Alterações futuras exigem revisão dos contratos e dos
consumidores; o chat não concede autoridade financeira.
