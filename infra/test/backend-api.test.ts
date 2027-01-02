import * as cdk from 'aws-cdk-lib';
import { Match, Template } from 'aws-cdk-lib/assertions';
import { InfraStack } from '../lib/infra-stack';

describe('CloudWise Backend APIs', () => {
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

  test('creates exactly two Lambda functions', () => {
    template.resourceCountIs('AWS::Lambda::Function', 2);
  });

  test.each([
    ['buyer', 180],
    ['seller', 120],
  ])('configures %s container runtime', (service, timeout) => {
    template.hasResourceProperties('AWS::Lambda::Function', {
      FunctionName: `cloudwise-${service}-api-dev`,
      PackageType: 'Image',
      Architectures: ['x86_64'],
      MemorySize: 1024,
      Timeout: timeout,
      ReservedConcurrentExecutions: 3,
      Environment: {
        Variables: Match.objectLike({
          APP_ENV: 'production',
          COGNITO_USER_POOL_ID: Match.anyValue(),
          COGNITO_CLIENT_ID: Match.anyValue(),
          OWNERSHIP_TABLE_NAME: Match.anyValue(),
        }),
      },
    });
  });

  test('creates two buffered HTTPS endpoints', () => {
    template.resourceCountIs('AWS::Lambda::Url', 2);

    const urls = template.findResources('AWS::Lambda::Url');

    for (const url of Object.values(urls)) {
      expect(url.Properties.AuthType).toBe('NONE');
      expect(url.Properties.InvokeMode).toBe('BUFFERED');
    }
  });

  test('connects Buyer API to AgentCore and Seller', () => {
    template.hasResourceProperties('AWS::Lambda::Function', {
      FunctionName: 'cloudwise-buyer-api-dev',
      Environment: {
        Variables: Match.objectLike({
          AGENTCORE_RUNTIME_ARN: {
            'Fn::GetAtt': [
              Match.stringLikeRegexp('^BuyerAgentCoreRuntime'),
              'AgentRuntimeArn',
            ],
          },
          SELLER_API_URL: {
            'Fn::GetAtt': [
              Match.stringLikeRegexp('^SellerApiFunctionFunctionUrl'),
              'FunctionUrl',
            ],
          },
          FRONTEND_URL: {
            Ref: 'FrontendUrl',
          },
        }),
      },
    });
  });

  test('connects Seller to private signing runtime and recipient', () => {
    template.hasResourceProperties('AWS::Lambda::Function', {
      FunctionName: 'cloudwise-seller-api-dev',
      Environment: {
        Variables: Match.objectLike({
          SELLER_ORDERS_TABLE: Match.anyValue(),
          SELLER_ADDRESS: {
            Ref: 'SellerAddress',
          },
          PAYMENTS_SIGNING_FUNCTION_ARN: {
            Ref: 'SigningFunctionArn',
          },
          CLOUDWISE_FINANCIAL_POLICIES: {
            Ref: 'FinancialPolicies',
          },
        }),
      },
    });
  });

  test('disables Seller offers by default', () => {
    template.hasParameter('SellerAddress', {
      Type: 'String',
      Default: '',
      AllowedPattern:
        '^(?:|0x(?!(?:1{40}|0{40})$)[0-9a-fA-F]{40})$',
    });
  });

  test('validates Seller recipient address constraints', () => {
    const parameter =
      template.toJSON().Parameters.SellerAddress;

    const pattern = new RegExp(parameter.AllowedPattern);

    expect(pattern.test('')).toBe(true);

    expect(
      pattern.test(
        '0x12189efF203Be540a71552D257e54c1DAF0C3F80',
      ),
    ).toBe(true);

    expect(pattern.test(`0x${'1'.repeat(40)}`)).toBe(false);
    expect(pattern.test(`0x${'0'.repeat(40)}`)).toBe(false);
    expect(pattern.test(`0x${'g'.repeat(40)}`)).toBe(false);
    expect(pattern.test(`0x${'a'.repeat(39)}`)).toBe(false);
    expect(pattern.test(`0x${'a'.repeat(41)}`)).toBe(false);
    expect(pattern.test('invalid-address')).toBe(false);
  });

  test('does not inject Seller recipient into Buyer API', () => {
    const functions = template.findResources(
      'AWS::Lambda::Function',
      {
        Properties: {
          FunctionName: 'cloudwise-buyer-api-dev',
        },
      },
    );

    expect(Object.keys(functions)).toHaveLength(1);

    for (const fn of Object.values(functions)) {
      expect(fn.Properties.Environment.Variables)
        .not.toHaveProperty('SELLER_ADDRESS');
    }
  });

  test('denies financial authorizations by default', () => {
    template.hasParameter('FinancialPolicies', {
      Type: 'String',
      Default: '{}',
      NoEcho: true,
    });
  });

  test('does not expose KMS configuration to APIs', () => {
    const functions = template.findResources(
      'AWS::Lambda::Function',
    );

    for (const fn of Object.values(functions)) {
      const variables = fn.Properties.Environment.Variables;

      expect(variables).not.toHaveProperty(
        'PAYMENTS_KMS_KEY_ARN',
      );
    }
  });

  test('grants AgentCore invocation only to Buyer API', () => {
    const policies = template.findResources('AWS::IAM::Policy');

    const buyerPolicies = Object.entries(policies)
      .filter(([id]) => id.startsWith('BackendRolesBuyerRole'));

    const sellerPolicies = Object.entries(policies)
      .filter(([id]) => id.startsWith('BackendRolesSellerRole'));

    expect(JSON.stringify(buyerPolicies))
      .toContain('bedrock-agentcore:InvokeAgentRuntime');

    expect(JSON.stringify(sellerPolicies))
      .not.toContain('bedrock-agentcore:InvokeAgentRuntime');
  });

  test('configures backend log retention', () => {
    for (const service of ['buyer', 'seller']) {
      template.hasResourceProperties('AWS::Logs::LogGroup', {
        LogGroupName: `/aws/lambda/cloudwise-${service}-api-dev`,
        RetentionInDays: 7,
      });
    }
  });
});
