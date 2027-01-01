import * as path from 'node:path';
import * as cdk from 'aws-cdk-lib';
import * as agentcore from 'aws-cdk-lib/aws-bedrockagentcore';
import * as assets from 'aws-cdk-lib/aws-ecr-assets';
import * as iam from 'aws-cdk-lib/aws-iam';
import { Construct } from 'constructs';

export interface BuyerAgentCoreProps {
  readonly sellerApiUrl: string;
}

export class BuyerAgentCore extends Construct {
  public readonly runtime: agentcore.CfnRuntime;
  public readonly executionRole: iam.Role;

  constructor(
    scope: Construct,
    id: string,
    props: BuyerAgentCoreProps,
  ) {
    super(scope, id);

    const stack = cdk.Stack.of(this);

    const modelId =
      'us.anthropic.claude-haiku-4-5-20251001-v1:0';

    const foundationModelId =
      'anthropic.claude-haiku-4-5-20251001-v1:0';

    const image = new assets.DockerImageAsset(this, 'RuntimeImage', {
      directory: path.resolve(__dirname, '../..'),
      file: 'buyer/Dockerfile.agentcore',
      platform: assets.Platform.LINUX_ARM64,
      ignoreMode: cdk.IgnoreMode.DOCKER,
      exclude: [
        '**',
        '!buyer',
        '!buyer/**',
        '!contracts',
        '!contracts/**',
        'buyer/.venv',
        'buyer/.venv/**',
        'buyer/tests',
        'buyer/tests/**',
        'buyer/.env*',
        '**/__pycache__',
        '**/.pytest_cache',
        '**/.mypy_cache',
        '**/.ruff_cache',
        '**/*.pem',
        '**/*.key',
        '**/.env',
        '**/.env.*',
      ],
    });

    this.executionRole = new iam.Role(this, 'ExecutionRole', {
      assumedBy: new iam.ServicePrincipal(
        'bedrock-agentcore.amazonaws.com',
        {
          conditions: {
            StringEquals: {
              'aws:SourceAccount': stack.account,
            },
            ArnLike: {
              'aws:SourceArn':
                `arn:${stack.partition}:bedrock-agentcore:` +
                `${stack.region}:${stack.account}:*`,
            },
          },
        },
      ),
      description: 'CloudWise Buyer AgentCore execution role',
    });

    image.repository.grantPull(this.executionRole);

    const executionPolicy = new iam.Policy(this, 'ExecutionPolicy', {
      statements: [
        new iam.PolicyStatement({
          actions: ['ecr:GetAuthorizationToken'],
          resources: ['*'],
        }),

        new iam.PolicyStatement({
          actions: [
            'bedrock:InvokeModel',
            'bedrock:InvokeModelWithResponseStream',
          ],
          resources: [
            `arn:${stack.partition}:bedrock:${stack.region}:` +
              `${stack.account}:inference-profile/${modelId}`,

            `arn:${stack.partition}:bedrock:us-*::` +
              `foundation-model/${foundationModelId}`,
          ],
        }),

        new iam.PolicyStatement({
          actions: [
            'logs:CreateLogGroup',
            'logs:CreateLogStream',
            'logs:PutLogEvents',
            'logs:DescribeLogStreams',
          ],
          resources: [
            `arn:${stack.partition}:logs:${stack.region}:` +
              `${stack.account}:log-group:/aws/bedrock-agentcore/runtimes/*`,
          ],
        }),

        new iam.PolicyStatement({
          actions: ['logs:DescribeLogGroups'],
          resources: ['*'],
        }),

        new iam.PolicyStatement({
          actions: ['cloudwatch:PutMetricData'],
          resources: ['*'],
          conditions: {
            StringEquals: {
              'cloudwatch:namespace': 'bedrock-agentcore',
            },
          },
        }),
      ],
    });

    executionPolicy.attachToRole(this.executionRole);

    this.runtime = new agentcore.CfnRuntime(this, 'Runtime', {
      agentRuntimeName: 'cloudwise_buyer_agent',
      description: 'CloudWise intelligent FinOps Buyer Agent',
      agentRuntimeArtifact: {
        containerConfiguration: {
          containerUri: image.imageUri,
        },
      },
      roleArn: this.executionRole.roleArn,
      protocolConfiguration: 'HTTP',
      networkConfiguration: {
        networkMode: 'PUBLIC',
      },
      environmentVariables: {
        APP_ENV: 'production',
        AWS_REGION: stack.region,
        BEDROCK_MODEL_ID: modelId,
        SELLER_API_URL: props.sellerApiUrl,
        LOG_LEVEL: 'INFO',
      },
    });

    this.runtime.node.addDependency(executionPolicy);
    this.runtime.node.addDependency(this.executionRole);
  }
}
