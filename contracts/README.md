# Contratos de integração

Esta pasta define como as partes do CloudWise trocam informações.
É um acordo sobre quais dados enviar, receber e conferir.

## O que foi feito

- Documentamos a comunicação implementada entre o agente comprador,
  o vendedor e o módulo de pagamentos.
- Definimos o formato de uma oferta de plano de adequação AWS.
- Separamos o custo mensal estimado da infraestrutura do preço
  cobrado pelo plano.
- Definimos regras para os campos, como tipos, valores mínimos
  e rede de testes permitida.

## Arquivos

- seller-payments-v1.md: descreve ofertas, pedidos, autorizações,
  pagamentos, entregas e regras de aplicação.
- offer.schema.json: funciona como um formulário com regras,
  indicando os campos obrigatórios e os valores aceitos em uma oferta.

## Exemplo dos valores

- 72000 centavos representam R$ 720 por mês de infraestrutura simulada.
- "1000000" unidades representam 1 USDC de teste pelo plano.

São valores diferentes: um ajuda a estimar a economia;
o outro representa o preço da compra demonstrada.

## Estado atual

Os esquemas e exemplos são usados pelos componentes integrados.
Autenticação Cognito, pedidos, autorização, checkout, confirmação e
recuperação estão implementados. Compras automática e com aprovação humana
foram validadas na AWS; [as evidências](../docs/technical-validation.md)
distinguem esses exercícios dos testes automatizados.

Esses arquivos não executam pagamentos nem alteram recursos AWS.

## Oferta de exemplo

O arquivo examples/offer.json demonstra o formato de uma oferta.

Ele usa custos fictícios, destinatário ilustrativo e disponibilidade
desativada. Não deve ser usado para realizar pagamentos.

A validação contra o esquema verifica se os dados estão no formato
esperado. Ela não comprova compatibilidade técnica, autorização
financeira ou que o destinatário é permitido pela empresa.

## Formatos da contratação

O arquivo transaction.schema.json define os formatos dos registros:

- Pedido: o que foi solicitado e quais condições foram aceitas.
- Autorização: quem permitiu a compra e em quais condições.
- Pagamento: a tentativa financeira e seu resultado.
- Entrega: o plano personalizado recebido pelo comprador.
- Comprovante: as referências que conectam a operação.

O arquivo examples/order-request.json mostra como o Buyer solicita
um pedido sem escolher livremente o preço ou o destinatário.

Os esquemas conferem o preenchimento dos dados. O backend também
precisa aplicar as regras de segurança, orçamento e compatibilidade.

Os contratos são a referência da integração atual. Alterações exigem
revisão dos consumidores e testes. Consulte também os contratos de
[empresa](company-ownership-v1.md), [autorização](payment-authorization-v1.md)
e [checkout](payment-checkout-v1.md).

## Validação realizada

Os esquemas foram verificados e os exemplos de oferta e solicitação
de pedido foram aceitos.

Também foi verificada a rejeição de campos indevidos no pedido:
empresa, usuário, preço e destinatário, além de uma data inválida.

Para validar datas com Python, usar jsonschema[format-nongpl]==4.23.0
com FormatChecker. A instalação básica pode não incluir
a dependência necessária à verificação de date-time.

Essa validação não substitui os testes das regras de negócio
nem a revisão dos contratos pela equipe.
