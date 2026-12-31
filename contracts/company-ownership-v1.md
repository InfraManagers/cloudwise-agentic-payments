# Cadastro e propriedade da empresa — MVP

## Decisão

Cada usuário autenticado possui no máximo uma empresa fictícia.
A empresa pertence exclusivamente ao usuário que a cadastrou.
Não há compartilhamento entre usuários neste MVP.

## Jornada

1. Usuário convidado faz login pelo Cognito.
2. Backend identifica o usuário pelo sub do token validado.
3. Se não houver empresa vinculada, o frontend apresenta o cadastro.
4. Backend gera o company_id e registra o usuário proprietário.
5. Usuário informa infraestrutura AWS, necessidades e políticas.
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

## Integração pendente

Alinhar com Heleno:
- Persistência do cadastro e do vínculo com o usuário.
- Consulta confiável da propriedade da empresa e da tarefa.
- Transporte autenticado desse contexto entre os componentes.

Alinhar com Paulo:
- Tela de cadastro inicial.
- Entrada dos dados de infraestrutura.
- Configuração de políticas e aprovação de compras.

Esta decisão define o fluxo. O cadastro e sua integração ainda
precisam ser implementados.
