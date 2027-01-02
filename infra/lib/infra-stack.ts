import * as cdk from 'aws-cdk-lib';
import * as cognito from 'aws-cdk-lib/aws-cognito';
import * as dynamodb from 'aws-cdk-lib/aws-dynamodb';
import { Construct } from 'constructs';
import { BuyerAgentCore } from './agentcore';
import { BackendRoles } from './backend-roles';
import { BackendApi } from './backend-api';
import * as iam from 'aws-cdk-lib/aws-iam';

export class InfraStack extends cdk.Stack {
  public readonly userPool: cognito.UserPool;
  public readonly userPoolClient: cognito.UserPoolClient;
  public readonly ownershipTable: dynamodb.Table;
  public readonly ordersTable: dynamodb.Table;
  public readonly buyerAgentCore: BuyerAgentCore;
  public readonly backendRoles: BackendRoles;
  public readonly sellerApi: BackendApi;
  public readonly buyerApi: BackendApi;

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

    this.backendRoles = new BackendRoles(this, 'BackendRoles', {
      ownershipTable: this.ownershipTable,
      ordersTable: this.ordersTable,
    });

    const frontendUrl = new cdk.CfnParameter(this, 'FrontendUrl', {
      type: 'String',
      default: 'http://localhost:5173',
      description: 'Allowed frontend origin',
      allowedPattern: 'https://[^/]+|http://localhost:5173',
    });

    const financialPolicies = new cdk.CfnParameter(
      this,
      'FinancialPolicies',
      {
        type: 'String',
        default: '{}',
        noEcho: true,
        description: 'Operator-controlled testnet financial policies',
      },
    );

    const signingFunctionArn = new cdk.CfnParameter(
      this,
      'SigningFunctionArn',
      {
        type: 'String',
        default: '',
        description: 'Private signing Lambda ARN',
      },
    );

        const sellerAddress = new cdk.CfnParameter(
      this,
      'SellerAddress',
      {
        type: 'String',
        default: '',
        description: 'Authorized Seller wallet address on Base Sepolia',
        allowedPattern:
          '^(?:|0x(?!(?:1{40}|0{40})$)[0-9a-fA-F]{40})$',
        constraintDescription:
          'Provide an empty value or a valid non-placeholder EVM address.',
      },
    );

    const sharedEnvironment = {
      APP_ENV: 'production',
      LOG_LEVEL: 'INFO',
      COGNITO_USER_POOL_ID: this.userPool.userPoolId,
      COGNITO_CLIENT_ID: this.userPoolClient.userPoolClientId,
      OWNERSHIP_TABLE_NAME: this.ownershipTable.tableName,
    };

    this.sellerApi = new BackendApi(this, 'SellerApi', {
      service: 'seller',
      role: this.backendRoles.sellerRole,
      environment: {
        ...sharedEnvironment,
        SELLER_ORDERS_TABLE: this.ordersTable.tableName,
        SELLER_ADDRESS: sellerAddress.valueAsString,
        CLOUDWISE_FINANCIAL_POLICIES:
          financialPolicies.valueAsString,
        PAYMENTS_SIGNING_FUNCTION_ARN:
          signingFunctionArn.valueAsString,
        BASE_SEPOLIA_RPC_URL:
          'https://base-sepolia-rpc.publicnode.com',
      },
    });

    this.buyerAgentCore = new BuyerAgentCore(
      this,
      'BuyerAgentCore',
      {
        sellerApiUrl: this.sellerApi.endpoint.url,
      },
    );

    this.backendRoles.buyerRole.addToPrincipalPolicy(
      new iam.PolicyStatement({
        actions: ['bedrock-agentcore:InvokeAgentRuntime'],
        resources: [
          this.buyerAgentCore.runtime.attrAgentRuntimeArn,
          `${this.buyerAgentCore.runtime.attrAgentRuntimeArn}/runtime-endpoint/*`,
        ],
      }),
    );

    this.buyerApi = new BackendApi(this, 'BuyerApi', {
      service: 'buyer',
      role: this.backendRoles.buyerRole,
      environment: {
        ...sharedEnvironment,
        SELLER_API_URL: this.sellerApi.endpoint.url,
        FRONTEND_URL: frontendUrl.valueAsString,
        AGENTCORE_RUNTIME_ARN:
          this.buyerAgentCore.runtime.attrAgentRuntimeArn,
      },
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
