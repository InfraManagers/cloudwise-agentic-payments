# Contratos de integração

Esta pasta define como as partes do CloudWise trocam informações.
É um acordo sobre quais dados enviar, receber e conferir.

## O que foi feito

- Documentamos a proposta de comunicação entre o agente comprador,
  o vendedor e o módulo de pagamentos.
- Definimos o formato de uma oferta de plano de adequação AWS.
- Separamos o custo mensal estimado da infraestrutura do preço
  cobrado pelo plano.
- Definimos regras para os campos, como tipos, valores mínimos
  e rede de testes permitida.

## Arquivos

- seller-payments-v1.md: descreve ofertas, pedidos, autorizações,
  pagamentos, entregas e pontos que precisam de alinhamento.
- offer.schema.json: funciona como um formulário com regras,
  indicando os campos obrigatórios e os valores aceitos em uma oferta.

## Exemplo dos valores

- 72000 centavos representam R$ 720 por mês de infraestrutura simulada.
- "1000000" unidades representam 1 USDC de teste pelo plano.

São valores diferentes: um ajuda a estimar a economia;
o outro representa o preço da compra demonstrada.

## Estado atual

A documentação e o formato da oferta foram criados.
O arquivo JSON foi conferido quanto à sintaxe.

Ainda falta validar ofertas de exemplo, alinhar as pendências
com a equipe e implementar os endpoints.

Esses arquivos não executam pagamentos nem alteram recursos AWS.

## Oferta de exemplo

O arquivo examples/offer.json demonstra o formato de uma oferta.

Ele usa custos fictícios, destinatário ilustrativo e disponibilidade
desativada. Não deve ser usado para realizar pagamentos.

A validação contra o esquema verifica se os dados estão no formato
esperado. Ela não comprova compatibilidade técnica, autorização
financeira ou que o destinatário é permitido pela empresa.
