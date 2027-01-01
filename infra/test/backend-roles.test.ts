import * as cdk from 'aws-cdk-lib';
import { Match, Template } from 'aws-cdk-lib/assertions';
import { InfraStack } from '../lib/infra-stack';

describe('CloudWise Backend Roles', () => {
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

  test.each([
    'cloudwise-buyer-api-dev',
    'cloudwise-seller-api-dev',
  ])('creates isolated Lambda role %s', (roleName) => {
    template.hasResourceProperties('AWS::IAM::Role', {
      RoleName: roleName,
      AssumeRolePolicyDocument: {
        Statement: Match.arrayWith([
          Match.objectLike({
            Effect: 'Allow',
            Action: 'sts:AssumeRole',
            Principal: {
              Service: 'lambda.amazonaws.com',
            },
          }),
        ]),
      },
    });
  });

  test('explicitly denies direct KMS signing', () => {
    const policies = template.findResources('AWS::IAM::Policy');

    const backendPolicies = Object.entries(policies)
      .filter(([id]) => id.startsWith('BackendRoles'));

    expect(backendPolicies).toHaveLength(2);

    for (const [, policy] of backendPolicies) {
      expect(policy.Properties.PolicyDocument.Statement)
        .toEqual(expect.arrayContaining([
          expect.objectContaining({
            Effect: 'Deny',
            Action: 'kms:Sign',
            Resource: '*',
          }),
        ]));
    }
  });

  test('does not grant Buyer access to financial orders', () => {
    const policies = template.findResources('AWS::IAM::Policy');

    const buyerPolicies = Object.entries(policies)
      .filter(([id]) => id.startsWith('BackendRolesBuyerRole'));

    expect(buyerPolicies.length).toBeGreaterThan(0);

    expect(JSON.stringify(buyerPolicies))
      .not.toContain('OrdersTable');

    expect(JSON.stringify(buyerPolicies))
      .not.toContain('lambda:InvokeFunction');
  });
});
