# Revisão de autorização do AgentCore

Configuração revisada em 2027-01-01: conta 631570928305, região us-east-1, runtime cloudwise_buyer_agent, imagem ECR e rede PUBLIC.

## Autorização de criação e tagging

O CloudTrail confirmou Project=CloudWise, Environment=dev, ManagedBy=CDK e as tags de sistema do CloudFormation na chamada CreateAgentRuntime. A criação solicita TagResource no ARN runtime/* antes de existir um identificador específico.

- CreateAgentRuntime exige Project=CloudWise.
- TagResource permite runtime/* e identidades automáticas do diretório default apenas na conta/região do projeto, exige Project=CloudWise na requisição e recusa recursos já marcados com outro projeto.
- CreateAgentRuntimeEndpoint e CreateWorkloadIdentity atendem às verificações automáticas que podem não trazer contexto de tags. Quando Project está presente, exige CloudWise.
- Consulta, atualização, exclusão e gerenciamento de tags de runtimes/endpoints existentes permanecem limitados a cloudwise_buyer_agent-*.
- DeleteWorkloadIdentity permite o diretório default e somente identidades cloudwise_buyer_agent-*.
- ListAgentRuntimes e ListAgentRuntimeEndpoints usam Resource=* porque não suportam autorização por recurso; a condição exige us-east-1.

## Dependências complementares

A revisão inclui os handlers create/read/update/delete/list do schema regional de AWS::BedrockAgentCore::Runtime. IAM PassRole permanece limitado às roles e serviços já definidos. A service-linked role AWSServiceRoleForBedrockAgentCoreRuntimeIdentity já existe; não foi concedida criação genérica de roles.

O template atual não configura VPC, artefato S3, capacity provider customizado, segredos OAuth ou workloadIdentityTemplateArn. Permissões condicionais correspondentes não foram liberadas.

## Bloqueios e limite de tamanho

CloudWiseCdkExecution continua sendo usada tanto como política de execução quanto como permissions boundary. CloudWiseRuntimeBoundary das aplicações permanece inalterada. Foram preservados os bloqueios de assinatura KMS, administração da chave financeira, acesso à PaymentRole e alteração do signer privado.

A criação e substituição de boundaries das roles de aplicação exigem CloudWiseRuntimeBoundary. Remoção de boundaries permanece explicitamente negada. A política foi compactada para 6127/6144 caracteres. As famílias de ações usadas na compactação foram comparadas ao catálogo oficial atual da AWS e correspondem às ações anteriormente declaradas; os ARNs permanecem restritos.

## Validação

- 41 cenários da política candidata e do boundary passaram no simulador IAM.
- Casos incluem runtime/*, tags reais do CloudTrail, ausência/troca de Project, criação automática de endpoints/identidade, operações de ciclo de vida, conta/região diferentes e bloqueios financeiros.
- IAM Access Analyzer: nenhum achado.
- A confirmação operacional depende da execução do deploy. --no-rollback preserva recursos após falhas; não dispensa conferir o estado da stack antes de decidir pela limpeza.

Referências:

- https://docs.aws.amazon.com/service-authorization/latest/reference/list_bedrock-agentcore.html
- https://docs.aws.amazon.com/cdk/v2/guide/ref-cli-cmd-deploy.html
- https://docs.aws.amazon.com/service-authorization/latest/reference/reference_policies_actions-resources-contextkeys.html
