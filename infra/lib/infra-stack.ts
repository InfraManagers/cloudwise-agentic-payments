import * as cdk from 'aws-cdk-lib';
import * as cognito from 'aws-cdk-lib/aws-cognito';
import * as dynamodb from 'aws-cdk-lib/aws-dynamodb';
import { Construct } from 'constructs';
import { BuyerAgentCore } from './agentcore';

export class InfraStack extends cdk.Stack {
  public readonly userPool: cognito.UserPool;
  public readonly userPoolClient: cognito.UserPoolClient;
  public readonly ownershipTable: dynamodb.Table;
  public readonly ordersTable: dynamodb.Table;
  public readonly buyerAgentCore: BuyerAgentCore;

  constructor(scope: Construct, id: string, props?: cdk.StackProps) {
    super(scope, id, props);

    this.userPool = new cognito.UserPool(this, 'UserPool', {
      userPoolName: 'cloudwise-users',
      selfSignUpEnabled: true,
      signInAliases: {
        email: true,
      },
      autoVerify: {
        email: true,
      },
      standardAttributes: {
        email: {
          required: true,
          mutable: true,
        },
      },
      passwordPolicy: {
        minLength: 12,
        requireLowercase: true,
        requireUppercase: true,
        requireDigits: true,
        requireSymbols: true,
      },
      accountRecovery: cognito.AccountRecovery.EMAIL_ONLY,
      removalPolicy: cdk.RemovalPolicy.RETAIN,
      deletionProtection: true,
    });

    this.userPoolClient = this.userPool.addClient('FrontendClient', {
      userPoolClientName: 'cloudwise-frontend',
      generateSecret: false,
      preventUserExistenceErrors: true,
      authFlows: {
        userSrp: true,
      },
      accessTokenValidity: cdk.Duration.hours(1),
      idTokenValidity: cdk.Duration.hours(1),
      refreshTokenValidity: cdk.Duration.days(7),
      enableTokenRevocation: true,
    });

    this.ownershipTable = this.createTable(
      'OwnershipTable',
      'cloudwise-ownership',
    );

    this.ordersTable = this.createTable(
      'OrdersTable',
      'cloudwise-orders',
    );

    const sellerApiUrl = new cdk.CfnParameter(
      this,
      'SellerApiUrl',
      {
        type: 'String',
        description: 'HTTPS endpoint of the CloudWise Seller API',
        allowedPattern: 'https://.+',
      },
    );

    this.buyerAgentCore = new BuyerAgentCore(this, 'BuyerAgentCore', {
      sellerApiUrl: sellerApiUrl.valueAsString,
    });

    new cdk.CfnOutput(this, 'AgentCoreRuntimeArn', {
      value: this.buyerAgentCore.runtime.attrAgentRuntimeArn,
    });

    new cdk.CfnOutput(this, 'UserPoolId', {
      value: this.userPool.userPoolId,
    });

    new cdk.CfnOutput(this, 'UserPoolClientId', {
      value: this.userPoolClient.userPoolClientId,
    });

    new cdk.CfnOutput(this, 'OwnershipTableName', {
      value: this.ownershipTable.tableName,
    });

    new cdk.CfnOutput(this, 'OrdersTableName', {
      value: this.ordersTable.tableName,
    });

    cdk.Tags.of(this).add('Project', 'CloudWise');
    cdk.Tags.of(this).add('Environment', 'dev');
    cdk.Tags.of(this).add('ManagedBy', 'CDK');
  }

  private createTable(
    id: string,
    tableName: string,
  ): dynamodb.Table {
    return new dynamodb.Table(this, id, {
      tableName,
      partitionKey: {
        name: 'pk',
        type: dynamodb.AttributeType.STRING,
      },
      sortKey: {
        name: 'sk',
        type: dynamodb.AttributeType.STRING,
      },
      billingMode: dynamodb.BillingMode.PAY_PER_REQUEST,
      encryption: dynamodb.TableEncryption.AWS_MANAGED,
      pointInTimeRecoverySpecification: {
        pointInTimeRecoveryEnabled: true,
      },
      deletionProtection: true,
      removalPolicy: cdk.RemovalPolicy.RETAIN,
    });
  }
}
