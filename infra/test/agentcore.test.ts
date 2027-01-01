import * as cdk from 'aws-cdk-lib';
import { Match, Template } from 'aws-cdk-lib/assertions';
import { InfraStack } from '../lib/infra-stack';

describe('CloudWise AgentCore Infrastructure', () => {
  let template: Template;

  beforeAll(() => {
    const app = new cdk.App();

    const stack = new InfraStack(app, 'TestStack', {
      env: {
        account: '123456789012',
        region: 'us-east-1',
      },
    });

    template = Template.fromStack(stack);
  });

  test('creates exactly one AgentCore Runtime', () => {
    template.resourceCountIs(
      'AWS::BedrockAgentCore::Runtime',
      1,
    );
  });

  test('configures HTTP runtime and Bedrock model', () => {
    template.hasResourceProperties(
      'AWS::BedrockAgentCore::Runtime',
      {
        AgentRuntimeName: 'cloudwise_buyer_agent',
        ProtocolConfiguration: 'HTTP',
        NetworkConfiguration: {
          NetworkMode: 'PUBLIC',
        },
        AgentRuntimeArtifact: {
          ContainerConfiguration: {
            ContainerUri: Match.anyValue(),
          },
        },
        EnvironmentVariables: {
          APP_ENV: 'production',
          AWS_REGION: 'us-east-1',
          BEDROCK_MODEL_ID:
            'us.anthropic.claude-haiku-4-5-20251001-v1:0',
          SELLER_API_URL: {
            'Fn::GetAtt': [
              Match.stringLikeRegexp('^SellerApiFunctionFunctionUrl'),
              'FunctionUrl',
            ],
          },
          LOG_LEVEL: 'INFO',
        },
      },
    );
  });

  test('restricts execution role to AgentCore service', () => {
    template.hasResourceProperties('AWS::IAM::Role', {
      AssumeRolePolicyDocument: {
        Statement: Match.arrayWith([
          Match.objectLike({
            Effect: 'Allow',
            Action: 'sts:AssumeRole',
            Principal: {
              Service: 'bedrock-agentcore.amazonaws.com',
            },
            Condition: {
              StringEquals: {
                'aws:SourceAccount': '123456789012',
              },
            },
          }),
        ]),
      },
    });
  });

  test('does not grant financial permissions', () => {
    const policies = template.findResources('AWS::IAM::Policy');
    const agentPolicies = Object.fromEntries(
      Object.entries(policies).filter(([id]) =>
        id.startsWith('BuyerAgentCore'),
      ),
    );

    expect(Object.keys(agentPolicies).length).toBeGreaterThan(0);

    const serialized = JSON.stringify(agentPolicies);

    expect(serialized).not.toContain('kms:Sign');
    expect(serialized).not.toContain('kms:*');
    expect(serialized).not.toContain('dynamodb:');
    expect(serialized).not.toContain('lambda:InvokeFunction');
    expect(serialized).not.toContain('sts:AssumeRole');
  });

  test('exports the runtime ARN', () => {
    template.hasOutput('AgentCoreRuntimeArn', {
      Value: Match.anyValue(),
    });
  });
});
