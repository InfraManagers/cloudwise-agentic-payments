import * as cdk from 'aws-cdk-lib';
import * as dynamodb from 'aws-cdk-lib/aws-dynamodb';
import * as iam from 'aws-cdk-lib/aws-iam';
import { Construct } from 'constructs';

export interface BackendRolesProps {
  readonly ownershipTable: dynamodb.ITable;
  readonly ordersTable: dynamodb.ITable;
}

export class BackendRoles extends Construct {
  public readonly buyerRole: iam.Role;
  public readonly sellerRole: iam.Role;

  constructor(
    scope: Construct,
    id: string,
    props: BackendRolesProps,
  ) {
    super(scope, id);

    this.buyerRole = new iam.Role(this, 'BuyerRole', {
      roleName: 'cloudwise-buyer-api-dev',
      assumedBy: new iam.ServicePrincipal('lambda.amazonaws.com'),
      description: 'CloudWise Buyer API execution role',
    });

    this.sellerRole = new iam.Role(this, 'SellerRole', {
      roleName: 'cloudwise-seller-api-dev',
      assumedBy: new iam.ServicePrincipal('lambda.amazonaws.com'),
      description: 'CloudWise Seller API execution role',
    });

    this.buyerRole.addToPrincipalPolicy(
      new iam.PolicyStatement({
        actions: [
          'dynamodb:GetItem',
          'dynamodb:PutItem',
        ],
        resources: [
          props.ownershipTable.tableArn,
        ],
      }),
    );

    this.sellerRole.addToPrincipalPolicy(
      new iam.PolicyStatement({
        actions: [
          'dynamodb:GetItem',
        ],
        resources: [
          props.ownershipTable.tableArn,
        ],
      }),
    );

    this.sellerRole.addToPrincipalPolicy(
      new iam.PolicyStatement({
        actions: [
          'dynamodb:GetItem',
          'dynamodb:PutItem',
          'dynamodb:UpdateItem',
          'dynamodb:ConditionCheckItem',
        ],
        resources: [
          props.ordersTable.tableArn,
        ],
      }),
    );

    for (const role of [this.buyerRole, this.sellerRole]) {
      role.addToPrincipalPolicy(
        new iam.PolicyStatement({
          effect: iam.Effect.DENY,
          actions: ['kms:Sign'],
          resources: ['*'],
        }),
      );
    }

    new cdk.CfnOutput(this, 'BuyerRoleName', {
      value: this.buyerRole.roleName,
    });

    new cdk.CfnOutput(this, 'SellerRoleName', {
      value: this.sellerRole.roleName,
    });
  }
}
