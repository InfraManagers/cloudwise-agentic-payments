# AgentCore: matriz de autorização de pais e filhos

Revisão de 2027-01-01 para a conta 631570928305, us-east-1, runtime cloudwise_buyer_agent, imagem ECR e rede PUBLIC.

## Correção e estado preservado

A verificação anterior não exercitava TagResource no diretório pai default. Esse ARN já era permitido para CreateWorkloadIdentity e DeleteWorkloadIdentity, mas faltava no caminho de tagging. A stack foi conferida em CREATE_FAILED e deve ser recuperada no lugar, sem limpeza ou exclusão.

O diretório default é compartilhado pelo serviço e foi encontrado sem tags. Suas chamadas automáticas podem não fornecer contexto de tags. A regra de metadados para esse ARN exato e para identidades cloudwise_buyer_agent-* usa StringEqualsIfExists: quando Project é informado na requisição ou já existe no recurso, seu valor deve ser CloudWise.

## Matriz aplicável

| Operação | Recursos cobertos | Condições |
| --- | --- | --- |
| CreateAgentRuntime | * na criação | RequestTag/Project=CloudWise |
| CreateAgentRuntimeEndpoint | runtime/* na conta/região | Project=CloudWise quando informado |
| CreateWorkloadIdentity | diretório default e identidades filhas na criação | Project=CloudWise quando informado |
| TagResource na criação | runtime/* e identidades filhas ainda sem ID | Project obrigatório na requisição; recusa ResourceTag/Project diferente |
| TagResource, UntagResource, ListTagsForResource e DeleteWorkloadIdentity | diretório default exato e identidades cloudwise_buyer_agent-* | Project da requisição e do recurso devem ser CloudWise quando presentes |
| Get/Update/Delete de runtime e endpoint | runtime cloudwise_buyer_agent-* e endpoints subordinados | Escopo nominal já existente |
| Tags de runtimes/endpoints existentes | runtime cloudwise_buyer_agent-* e endpoints subordinados | Escopo nominal já existente |
| ListAgentRuntimes / ListAgentRuntimeEndpoints | * | RequestedRegion=us-east-1 |

Permitir DeleteWorkloadIdentity no ARN do diretório é uma autorização sobre o recurso pai exigida para operar a identidade filha; não concede uma API de exclusão do diretório.

## Dependências transitivas e recursos

A matriz JSON registra o vínculo entre operações e ações: criação de runtime inclui endpoint, identidade automática, tagging e PassRole; atualização inclui endpoint, tags e PassRole; exclusão inclui endpoint e identidade. O verificador deriva testes de cada classe de recurso compatível: runtime, runtime-endpoint, workload-identity-directory e workload-identity. Pais e filhos são simulados separadamente, além dos ARNs genéricos usados na criação.

A matriz incorpora o catálogo oficial de recursos e os handlers regionais de AWS::BedrockAgentCore::Runtime. IAM PassRole mantém os serviços e as roles permitidos anteriormente. A service-linked role AWSServiceRoleForBedrockAgentCoreRuntimeIdentity já existe; não foi liberada criação genérica de roles. O template não habilita capacity provider customizado, workloadIdentityTemplateArn, artefato S3, VPC ou segredos OAuth; permissões condicionais dessas funcionalidades não foram adicionadas.

## Limites financeiros e tamanho

CloudWiseCdkExecution permanece como política de execução e permissions boundary. CloudWiseRuntimeBoundary das aplicações é idêntica à versão anterior. Continuam bloqueados: assinatura e administração da chave financeira, acesso à PaymentRole, alteração do signer privado, tokens de workload e APIs financeiras nativas do AgentCore.

A política candidata tem 6098/6144 caracteres. A compactação adicional usa famílias de ações Lambda/IAM/Cognito/DynamoDB/Logs comparadas ao catálogo oficial atual; os conjuntos de ações são equivalentes aos anteriores e os ARNs não foram ampliados nesses serviços.

## Validação e limites da evidência

Os testes incluem o erro observado no diretório pai, presença/ausência de tags, tentativa de outro Project, outros diretórios/contas/regiões e os bloqueios financeiros. Cada classe de pai e filho recebe casos de tagging durante a criação e de operações sobre recursos existentes.

Simulação IAM e Access Analyzer validam autorização; a confirmação operacional depende da recuperação da stack existente. Nenhum comando de limpeza deve ser executado nesta recuperação com --no-rollback.

Referências:
- https://docs.aws.amazon.com/service-authorization/latest/reference/list_bedrock-agentcore.html
- https://docs.aws.amazon.com/cdk/v2/guide/ref-cli-cmd-deploy.html
