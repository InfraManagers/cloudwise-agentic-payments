# Telas do CloudWise

Interface web do agente CloudWise: entrada, cadastro da empresa, recomendações
por servidor, aprovação da compra, comprovante, histórico e resultados.

React, TypeScript, Vite, ESLint, Prettier e Vitest. Requer Node.js 22.12 ou
mais novo.

## Como rodar

    npm ci
    npm run dev

Abra http://localhost:5173. Sem configuração, o sistema usa a fonte de dados
simulada: tudo roda no navegador, e um aviso na tela informa isso.

## Como usar a API do Buyer

Copie `.env.example` para `.env.local`, defina `VITE_DATA_SOURCE=buyer` e
preencha o endereço da API do Buyer e os códigos do Cognito (grupo de usuários
e cliente). Se faltar algum valor, o sistema para com uma mensagem clara. Ele
nunca volta para a simulação por conta própria.

A entrada usa o Cognito com SRP, como o cliente público criado no CDK.

O backend permite a origem configurada no parâmetro `FrontendUrl` do CDK.
No ambiente publicado, ela deve corresponder à origem HTTPS do Amplify;
http://localhost:5173 é a configuração padrão para desenvolvimento local.
As variáveis VITE são incorporadas no build. Depois de alterá-las, é
necessário gerar e publicar outro build para atualizar a versão hospedada.

As compras de uma empresa nova só funcionam depois que o time configura os
limites dela no servidor. Os códigos necessários (`company_id` e
`owner_user_id`) aparecem em "Regras de compra", com um botão para copiar.

## Verificações

    npm run lint
    npm run format:check
    npm run typecheck
    npm test
    npm run build

## Como o pagamento se comporta

- A conversa só pede explicações. Ela não tem acesso às chamadas de compra.
- As regras e os limites são aplicados pelo backend. A tela só mostra o resultado.
- Um pagamento sem resposta clara é tratado como possivelmente feito. O sistema
  confere o mesmo pedido e não oferece um segundo pagamento.
- O comprovante simulado não tem código de transação.

## Limites da API do Buyer hoje

- Não há como listar as análises, então os códigos delas ficam no navegador. O
  histórico não aparece em outro computador.
- A empresa não consegue ver nem mudar os valores das regras. O motivo do
  bloqueio de uma compra também não é informado.
- A decisão de não comprar fica só no navegador. A autorização no backend vence
  sozinha, sem reservar orçamento.
- Os pedidos por mês, usados no custo por mil pedidos, não fazem parte do
  contrato da análise e ficam no navegador.
