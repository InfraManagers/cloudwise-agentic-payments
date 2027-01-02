# Cadastro e propriedade da empresa — MVP

## Decisão

Cada usuário autenticado possui no máximo uma empresa fictícia.
A empresa pertence exclusivamente ao usuário que a cadastrou.
Não há compartilhamento entre usuários neste MVP.

## Jornada

1. Usuário cadastra sua conta e faz login pelo Cognito.
2. Backend identifica o usuário pelo sub do token validado.
3. Se não houver empresa vinculada, o frontend apresenta o cadastro.
4. Backend gera o company_id e registra o usuário proprietário.
5. Usuário informa infraestrutura AWS e necessidades; a política financeira
   é provisionada pelo operador e aplicada pelo backend.
6. O agente analisa os dados e atua dentro das autorizações concedidas.

Login não concede autorização automática para gastar.

## Identidade e propriedade

- user_id vem do sub de uma identidade autenticada e validada.
- company_id é gerado pelo backend.
- owner_user_id é definido pelo backend a partir do usuário autenticado.
- O formulário não escolhe o proprietário.
- O cadastro deve impedir duas empresas para o mesmo usuário,
  inclusive em requisições simultâneas.
- Atualizar os dados da empresa não permite trocar seu proprietário.

## Tarefas, pedidos e políticas

- Cada tarefa registra a empresa e o usuário responsáveis.
- Pedidos, políticas, pagamentos e entregas permanecem vinculados à empresa.
- O backend verifica a propriedade antes de consultar ou alterar dados.
- company_id enviado livremente pelo cliente não comprova autorização.
- O chat não pode trocar a empresa, o proprietário ou ampliar permissões.
- Sem política financeira válida, nenhuma assinatura de pagamento é permitida.

## Integração implementada

O Buyer expõe GET/POST /company e persiste o vínculo exclusivo em DynamoDB.
Tarefas autenticadas são criadas por POST /tasks e consultadas por seu ID.
Seller e signer consultam os mesmos registros de propriedade, usando o
usuário obtido do token Cognito validado. O frontend oferece cadastro inicial,
entrada de infraestrutura e aprovação explícita das compras.

As chamadas Buyer → Seller usam o access token no cabeçalho Authorization.
Seller → signer usa IAM InvokeFunction privado com o mesmo token no contrato
restrito do worker. Nenhum desses transportes aceita trocar a identidade por
um company_id livre no corpo.

Uma empresa nova só pode comprar após o operador provisionar sua política
nos dois serviços. O cadastro, sozinho, não concede orçamento ou assinatura.

Validação de isolamento entre empresas na AWS está registrada em
[technical-validation.md](../docs/technical-validation.md).
