import * as path from 'node:path';
import * as cdk from 'aws-cdk-lib';
import * as lambda from 'aws-cdk-lib/aws-lambda';
import * as iam from 'aws-cdk-lib/aws-iam';
import * as logs from 'aws-cdk-lib/aws-logs';
import * as assets from 'aws-cdk-lib/aws-ecr-assets';
import { Construct } from 'constructs';

export interface BackendApiProps {
  readonly service: 'buyer' | 'seller';
  readonly role: iam.Role;
  readonly environment: Record<string, string>;
}

export class BackendApi extends Construct {
  public readonly handler: lambda.DockerImageFunction;
  public readonly endpoint: lambda.FunctionUrl;

  constructor(
    scope: Construct,
    id: string,
    props: BackendApiProps,
  ) {
    super(scope, id);

    const service = props.service;
    const functionName = `cloudwise-${service}-api-dev`;

    const includedDirectories = service === 'buyer'
      ? ['buyer', 'contracts']
      : ['buyer', 'seller', 'payments', 'contracts'];

    const exclusions = [
      '**',
      '!requirements.txt',
      ...includedDirectories.flatMap((directory) => [
        `!${directory}`,
        `!${directory}/**`,
      ]),
      '**/.venv',
      '**/.venv/**',
      '**/venv',
      '**/venv/**',
      '**/tests',
      '**/tests/**',
      '**/__pycache__',
      '**/__pycache__/**',
      '**/.pytest_cache',
      '**/.mypy_cache',
      '**/.ruff_cache',
      '**/.env',
      '**/.env.*',
      '**/.aws',
      '**/.aws/**',
      '**/*.pem',
      '**/*.key',
    ];

    const logGroup = new logs.LogGroup(this, 'Logs', {
      logGroupName: `/aws/lambda/${functionName}`,
      retention: logs.RetentionDays.ONE_WEEK,
      removalPolicy: cdk.RemovalPolicy.RETAIN,
    });

    logGroup.grantWrite(props.role);

    this.handler = new lambda.DockerImageFunction(
      this,
      'Function',
      {
        functionName,
        description: `CloudWise ${service} API`,
        code: lambda.DockerImageCode.fromImageAsset(
          path.resolve(__dirname, '../..'),
          {
            file: `${service}/Dockerfile.lambda`,
            platform: assets.Platform.LINUX_AMD64,
            ignoreMode: cdk.IgnoreMode.DOCKER,
            exclude: exclusions,
          },
        ),
        architecture: lambda.Architecture.X86_64,
        role: props.role,
        memorySize: 1024,
        timeout: cdk.Duration.seconds(
          service === 'buyer' ? 180 : 120,
        ),
        reservedConcurrentExecutions: 3,
        environment: props.environment,
        logGroup,
      },
    );

    this.endpoint = this.handler.addFunctionUrl({
      authType: lambda.FunctionUrlAuthType.NONE,
      invokeMode: lambda.InvokeMode.BUFFERED,
    });

    new cdk.CfnOutput(this, 'ApiUrl', {
      value: this.endpoint.url,
    });

    new cdk.CfnOutput(this, 'FunctionArn', {
      value: this.handler.functionArn,
    });
  }
}
