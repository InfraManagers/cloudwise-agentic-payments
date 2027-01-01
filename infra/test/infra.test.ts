import * as cdk from 'aws-cdk-lib';
import { Match, Template } from 'aws-cdk-lib/assertions';
import { InfraStack } from '../lib/infra-stack';

describe('CloudWise Platform Infrastructure', () => {
  let template: Template;

  beforeAll(() => {
    const app = new cdk.App();
    const stack = new InfraStack(app, 'TestStack');

    template = Template.fromStack(stack);
  });

  test('creates one Cognito User Pool', () => {
    template.resourceCountIs('AWS::Cognito::UserPool', 1);
  });

  test('requires verified email and strong passwords', () => {
    template.hasResourceProperties('AWS::Cognito::UserPool', {
      UserPoolName: 'cloudwise-users',
      AutoVerifiedAttributes: ['email'],
      DeletionProtection: 'ACTIVE',
      Policies: {
        PasswordPolicy: {
          MinimumLength: 12,
          RequireLowercase: true,
          RequireUppercase: true,
          RequireNumbers: true,
          RequireSymbols: true,
        },
      },
    });
  });

  test('creates a public frontend client without secret', () => {
    template.hasResourceProperties('AWS::Cognito::UserPoolClient', {
      ClientName: 'cloudwise-frontend',
      GenerateSecret: false,
      PreventUserExistenceErrors: 'ENABLED',
      EnableTokenRevocation: true,
    });
  });

  test('creates exactly two DynamoDB tables', () => {
    template.resourceCountIs('AWS::DynamoDB::Table', 2);
  });

  test.each([
    'cloudwise-ownership',
    'cloudwise-orders',
  ])('configures secure persistence for %s', (tableName) => {
    template.hasResourceProperties('AWS::DynamoDB::Table', {
      TableName: tableName,
      BillingMode: 'PAY_PER_REQUEST',
      DeletionProtectionEnabled: true,
      SSESpecification: {
        SSEEnabled: true,
      },
      PointInTimeRecoverySpecification: {
        PointInTimeRecoveryEnabled: true,
      },
      KeySchema: Match.arrayWith([
        { AttributeName: 'pk', KeyType: 'HASH' },
        { AttributeName: 'sk', KeyType: 'RANGE' },
      ]),
    });
  });

  test('retains persistent tables on stack deletion', () => {
    template.allResources('AWS::DynamoDB::Table', {
      DeletionPolicy: 'Retain',
      UpdateReplacePolicy: 'Retain',
    });
  });

  test('retains the Cognito User Pool', () => {
    template.hasResource('AWS::Cognito::UserPool', {
      DeletionPolicy: 'Retain',
    });
  });

  test('does not create new financial KMS keys', () => {
    template.resourceCountIs('AWS::KMS::Key', 0);
  });

  test('does not create unnecessary SQS queues', () => {
    template.resourceCountIs('AWS::SQS::Queue', 0);
  });
});
