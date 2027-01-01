#!/usr/bin/env node
import * as cdk from 'aws-cdk-lib';
import { InfraStack } from '../lib/infra-stack';

const app = new cdk.App();

new InfraStack(app, 'CloudWisePlatformStack', {
  stackName: 'cloudwise-platform',
  env: {
    account: '631570928305',
    region: 'us-east-1',
  },
  description: 'CloudWise Agentic Payments platform infrastructure',
});
