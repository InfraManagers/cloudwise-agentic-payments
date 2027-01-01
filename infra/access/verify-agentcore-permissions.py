"""Read-only IAM regression checks for CloudWise deployment permissions."""
import argparse
import json
import subprocess
import tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ACCOUNT = '631570928305'
REGION = 'us-east-1'
ROLE = f'arn:aws:iam::{ACCOUNT}:role/cdk-hnb659fds-cfn-exec-role-{ACCOUNT}-{REGION}'
BASE = ['aws', '--profile', 'luisfilipe', '--region', REGION, '--cli-connect-timeout', '5', '--cli-read-timeout', '15']
ROOT = f'arn:aws:bedrock-agentcore:{REGION}:{ACCOUNT}:runtime/'
PARENT = ROOT + 'cloudwise_buyer_agent-0123456789'
ENDPOINT = PARENT + '/runtime-endpoint/DEFAULT'
DIRECTORY = f'arn:aws:bedrock-agentcore:{REGION}:{ACCOUNT}:workload-identity-directory/default'
IDENTITY = DIRECTORY + '/workload-identity/cloudwise_buyer_agent-0123456789'
APP_ROLE = f'arn:aws:iam::{ACCOUNT}:role/cloudwise-platform-BuyerAgentCoreExecutionRole8084C-YNCkQm2bw3zC'
PAYMENT_ROLE = f'arn:aws:iam::{ACCOUNT}:role/cloudwise-payments-dev-PaymentRole-2J0r0PKv5UKl'
BOUNDARY = f'arn:aws:iam::{ACCOUNT}:policy/CloudWiseRuntimeBoundary'
KEY = f'arn:aws:kms:{REGION}:{ACCOUNT}:key/50d82dd0-f140-42e5-908b-8c65afa51882'
SIGNER = f'arn:aws:lambda:{REGION}:{ACCOUNT}:function:cloudwise-payment-signer-dev'

def context(**values):
    return [{'ContextKeyName': key, 'ContextKeyType': 'stringList' if isinstance(value, list) else 'string', 'ContextKeyValues': value if isinstance(value, list) else [value]} for key, value in values.items()]

# Includes the six tag keys observed in the CloudTrail CreateAgentRuntime event.
tags = context(**{'aws:RequestTag/Project': 'CloudWise', 'aws:RequestTag/Environment': 'dev', 'aws:RequestTag/ManagedBy': 'CDK', 'aws:TagKeys': ['Project', 'Environment', 'ManagedBy', 'aws:cloudformation:stack-name', 'aws:cloudformation:logical-id', 'aws:cloudformation:stack-id']})
wrong_tags = context(**{'aws:RequestTag/Project': 'OtherProject'})
crud = ['bedrock-agentcore:GetAgentRuntime', 'bedrock-agentcore:UpdateAgentRuntime', 'bedrock-agentcore:DeleteAgentRuntime', 'bedrock-agentcore:GetAgentRuntimeEndpoint', 'bedrock-agentcore:UpdateAgentRuntimeEndpoint', 'bedrock-agentcore:DeleteAgentRuntimeEndpoint', 'bedrock-agentcore:UntagResource', 'bedrock-agentcore:ListTagsForResource']
listing = ['bedrock-agentcore:ListAgentRuntimes', 'bedrock-agentcore:ListAgentRuntimeEndpoints']

CASES = [
    ('create runtime with observed project tags', ['bedrock-agentcore:CreateAgentRuntime'], ['*'], tags, 'allowed'),
    ('create runtime without project is blocked', ['bedrock-agentcore:CreateAgentRuntime'], ['*'], [], 'implicitDeny'),
    ('create runtime with another project is blocked', ['bedrock-agentcore:CreateAgentRuntime'], ['*'], wrong_tags, 'implicitDeny'),
    ('reported runtime wildcard tagging with project', ['bedrock-agentcore:TagResource'], [ROOT + '*'], tags, 'allowed'),
    ('reported wildcard tagging without project is blocked', ['bedrock-agentcore:TagResource'], [ROOT + '*'], [], 'implicitDeny'),
    ('reported wildcard tagging with another project is blocked', ['bedrock-agentcore:TagResource'], [ROOT + '*'], wrong_tags, 'implicitDeny'),
    ('retagging a foreign project is blocked', ['bedrock-agentcore:TagResource'], [ROOT + 'other_agent-0123456789'], context(**{'aws:RequestTag/Project': 'CloudWise', 'aws:ResourceTag/Project': 'OtherProject'}), 'implicitDeny'),
    ('dependent automatic endpoint without tag context', ['bedrock-agentcore:CreateAgentRuntimeEndpoint'], [ROOT + '*'], [], 'allowed'),
    ('endpoint creation with project tags', ['bedrock-agentcore:CreateAgentRuntimeEndpoint'], [PARENT], tags, 'allowed'),
    ('endpoint creation with another project is blocked', ['bedrock-agentcore:CreateAgentRuntimeEndpoint'], [ROOT + '*'], wrong_tags, 'implicitDeny'),
    ('concrete CloudWise runtime and endpoint lifecycle', crud, [PARENT, ENDPOINT], [], 'allowed'),
    ('other runtime lifecycle is blocked', crud[:6], [ROOT + 'other_agent-0123456789', ROOT + 'other_agent-0123456789/runtime-endpoint/DEFAULT'], [], 'implicitDeny'),
    ('wildcard runtime lifecycle remains blocked', crud[:6], [ROOT + '*'], [], 'implicitDeny'),
    ('automatic workload identity creation', ['bedrock-agentcore:CreateWorkloadIdentity'], [DIRECTORY, DIRECTORY + '/workload-identity/*'], [], 'allowed'),
    ('workload identity creation with another project is blocked', ['bedrock-agentcore:CreateWorkloadIdentity'], [DIRECTORY, DIRECTORY + '/workload-identity/*'], wrong_tags, 'implicitDeny'),
    ('workload identity tagging with project', ['bedrock-agentcore:TagResource'], [DIRECTORY + '/workload-identity/*'], tags, 'allowed'),
    ('workload identity tagging without project is blocked', ['bedrock-agentcore:TagResource'], [DIRECTORY + '/workload-identity/*'], [], 'implicitDeny'),
    ('CloudWise workload identity cleanup', ['bedrock-agentcore:DeleteWorkloadIdentity'], [DIRECTORY, IDENTITY], [], 'allowed'),
    ('other workload identity deletion is blocked', ['bedrock-agentcore:DeleteWorkloadIdentity'], [DIRECTORY + '/workload-identity/other_agent-0123456789'], [], 'implicitDeny'),
    ('workload token retrieval remains blocked', ['bedrock-agentcore:GetWorkloadAccessToken', 'bedrock-agentcore:GetWorkloadAccessTokenForJWT', 'bedrock-agentcore:GetWorkloadAccessTokenForUserId'], [IDENTITY], [], 'implicitDeny'),
    ('regional runtime listing', listing, ['*'], context(**{'aws:RequestedRegion': REGION}), 'allowed'),
    ('listing in another region is blocked', listing, ['*'], context(**{'aws:RequestedRegion': 'us-west-2'}), 'implicitDeny'),
    ('runtime tagging in another account is blocked', ['bedrock-agentcore:TagResource'], ['arn:aws:bedrock-agentcore:us-east-1:021019538737:runtime/*'], tags, 'implicitDeny'),
    ('runtime tagging in another region is blocked', ['bedrock-agentcore:TagResource'], ['arn:aws:bedrock-agentcore:us-west-2:631570928305:runtime/*'], tags, 'implicitDeny'),
    ('KMS signing remains denied', ['kms:Sign'], [KEY], [], 'explicitDeny'),
    ('financial key administration remains blocked', ['kms:PutKeyPolicy', 'kms:ScheduleKeyDeletion', 'kms:DisableKey', 'kms:GetPublicKey'], [KEY], [], 'implicitDeny'),
    ('assuming payment role remains blocked', ['sts:AssumeRole'], [PAYMENT_ROLE], [], 'implicitDeny'),
    ('passing payment role remains blocked', ['iam:PassRole'], [PAYMENT_ROLE], context(**{'iam:PassedToService': 'lambda.amazonaws.com'}), 'implicitDeny'),
    ('modifying payment role remains blocked', ['iam:PutRolePolicy', 'iam:UpdateAssumeRolePolicy', 'iam:DeleteRole'], [PAYMENT_ROLE], [], 'implicitDeny'),
    ('private signer administration remains blocked', ['lambda:UpdateFunctionCode', 'lambda:UpdateFunctionConfiguration', 'lambda:DeleteFunction'], [SIGNER], [], 'implicitDeny'),
    ('passing project runtime role', ['iam:PassRole'], [APP_ROLE], context(**{'iam:PassedToService': 'bedrock-agentcore.amazonaws.com'}), 'allowed'),
    ('passing project runtime role to wrong service is blocked', ['iam:PassRole'], [APP_ROLE], context(**{'iam:PassedToService': 'lambda.amazonaws.com'}), 'implicitDeny'),
    ('creating bounded application role', ['iam:CreateRole', 'iam:PutRolePermissionsBoundary'], [APP_ROLE], context(**{'iam:PermissionsBoundary': BOUNDARY}), 'allowed'),
    ('creating role without boundary remains denied', ['iam:CreateRole'], [APP_ROLE], [], 'explicitDeny'),
    ('substituting another boundary remains denied', ['iam:PutRolePermissionsBoundary'], [APP_ROLE], context(**{'iam:PermissionsBoundary': f'arn:aws:iam::{ACCOUNT}:policy/OtherBoundary'}), 'explicitDeny'),
    ('removing any role boundary remains denied', ['iam:DeleteRolePermissionsBoundary'], [APP_ROLE, PAYMENT_ROLE, ROLE], [], 'explicitDeny'),
    ('creating unrelated role remains blocked', ['iam:CreateRole'], [f'arn:aws:iam::{ACCOUNT}:role/OtherRole'], context(**{'iam:PermissionsBoundary': BOUNDARY}), 'implicitDeny'),
    ('bootstrap SSM read preserved', ['ssm:GetParameters'], [f'arn:aws:ssm:{REGION}:{ACCOUNT}:parameter/cdk-bootstrap/hnb659fds/version'], [], 'allowed'),
    ('existing API URL permissions preserved', ['lambda:CreateFunctionUrlConfig', 'lambda:GetFunctionUrlConfig', 'lambda:UpdateFunctionUrlConfig', 'lambda:DeleteFunctionUrlConfig', 'lambda:PutFunctionConcurrency', 'lambda:GetFunctionConcurrency', 'lambda:DeleteFunctionConcurrency'], [f'arn:aws:lambda:{REGION}:{ACCOUNT}:function:cloudwise-buyer-api-dev', f'arn:aws:lambda:{REGION}:{ACCOUNT}:function:cloudwise-seller-api-dev'], [], 'allowed'),
    ('existing Cognito client operations preserved', ['cognito-idp:CreateUserPoolClient', 'cognito-idp:DescribeUserPoolClient', 'cognito-idp:UpdateUserPoolClient', 'cognito-idp:DeleteUserPoolClient'], [f'arn:aws:cognito-idp:{REGION}:{ACCOUNT}:userpool/us-east-1_AuditOnly'], [], 'allowed'),
    ('existing DynamoDB maintenance preserved', ['dynamodb:DescribeContinuousBackups', 'dynamodb:UpdateContinuousBackups', 'dynamodb:DescribeTimeToLive', 'dynamodb:UpdateTimeToLive'], [f'arn:aws:dynamodb:{REGION}:{ACCOUNT}:table/cloudwise-orders', f'arn:aws:dynamodb:{REGION}:{ACCOUNT}:table/cloudwise-ownership'], [], 'allowed'),
]

def hierarchy_cases(matrix):
    resources = matrix['resources']
    action_types = matrix['action_resource_types']
    # Compute the parent/child closure independently of the grants in the policy.
    creation_types = set(action_types['CreateWorkloadIdentity']) | set(action_types['CreateAgentRuntimeEndpoint'])
    assert creation_types <= set(action_types['TagResource'])
    assert 'workload-identity-directory' in creation_types
    cases = []
    for short, kinds in action_types.items():
        if short == 'CreateAgentRuntime':
            continue
        phase = 'creation' if short.startswith('Create') else 'existing'
        profiles = [tags] if short == 'TagResource' or short.startswith('Create') else [[]]
        if short in {'CreateWorkloadIdentity', 'CreateAgentRuntimeEndpoint'}:
            profiles.append([])
        for kind in kinds:
            arn = resources[kind][phase]
            for entries in profiles:
                cases.append((f'matrix {short} / {kind} / {phase} / {"tags" if entries else "no request tags"}', ['bedrock-agentcore:' + short], [arn], entries, 'allowed'))
    for kind in action_types['TagResource']:
        cases.append((f'transitive creation tagging / {kind}', ['bedrock-agentcore:TagResource'], [resources[kind]['creation']], tags, 'allowed'))
    directory = resources['workload-identity-directory']['existing']
    own_identity = resources['workload-identity']['existing']
    for arn, label in [(directory, 'directory parent'), (own_identity, 'owned identity child')]:
        cases.extend([
            (f'{label} tagging without request-tag context', ['bedrock-agentcore:TagResource'], [arn], [], 'allowed'),
            (f'{label} tagging with wrong requested project is blocked', ['bedrock-agentcore:TagResource'], [arn], wrong_tags, 'implicitDeny'),
            (f'{label} retagging another project is blocked', ['bedrock-agentcore:TagResource'], [arn], context(**{'aws:RequestTag/Project':'CloudWise','aws:ResourceTag/Project':'OtherProject'}), 'implicitDeny'),
            (f'{label} metadata operations on foreign project are blocked', ['bedrock-agentcore:ListTagsForResource','bedrock-agentcore:UntagResource'], [arn], context(**{'aws:ResourceTag/Project':'OtherProject'}), 'implicitDeny'),
        ])
    other_directory = directory.rsplit('/',1)[0] + '/other'
    for action in ['TagResource','UntagResource','ListTagsForResource','CreateWorkloadIdentity','DeleteWorkloadIdentity']:
        cases.append((f'other identity directory blocked for {action}', ['bedrock-agentcore:' + action], [other_directory], tags, 'implicitDeny'))
    for account,region in [('021019538737',REGION),(ACCOUNT,'us-west-2')]:
        foreign = f'arn:aws:bedrock-agentcore:{region}:{account}:workload-identity-directory/default'
        cases.append(('foreign account/region parent tagging is blocked '+foreign, ['bedrock-agentcore:TagResource'], [foreign], tags, 'implicitDeny'))
    cases.append(('native AgentCore payment APIs remain blocked', ['bedrock-agentcore:ProcessPayment','bedrock-agentcore:AuthorizePaymentIntent','bedrock-agentcore:CreatePaymentManager'], ['*'], [], 'implicitDeny'))
    return cases

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--candidate', type=Path)
    parser.add_argument('--matrix', type=Path, default=Path(__file__).with_name('agentcore-authorization-matrix.json'))
    args = parser.parse_args()
    matrix = json.loads(args.matrix.read_text())
    cases = CASES + hierarchy_cases(matrix)
    common = {'PolicySourceArn': ROLE}
    operation = 'simulate-principal-policy'
    if args.candidate:
        template = json.loads(args.candidate.read_text())
        policy = template['Resources']['CdkExecutionPolicy']['Properties']['PolicyDocument']
        policy_text = json.dumps(policy, separators=(',', ':'))
        if len(policy_text) > 6144:
            raise SystemExit('IAM policy exceeds 6144 characters.')
        common = {'PolicyInputList': [policy_text], 'PermissionsBoundaryPolicyInputList': [policy_text]}
        operation = 'simulate-custom-policy'
        print(f'Candidate policy: {len(policy_text)}/6144 characters', flush=True)
    with tempfile.TemporaryDirectory(prefix='cloudwise-auth-review-', dir='/tmp') as folder:
        def run(index_case):
            index, case = index_case
            label, actions, resources, entries, expected = case
            request = {**common, 'ActionNames': actions, 'ResourceArns': resources}
            if entries:
                request['ContextEntries'] = entries
            file = Path(folder) / f'{index}.json'
            file.write_text(json.dumps(request))
            result = subprocess.run(BASE + ['iam', operation, '--cli-input-json', 'file://' + str(file), '--output', 'json'], capture_output=True, text=True, timeout=45)
            if result.returncode:
                raise RuntimeError(label + ': ' + result.stderr.strip())
            evaluations = json.loads(result.stdout)['EvaluationResults']
            if not evaluations or any(e['EvalDecision'] != expected for e in evaluations):
                details = [{'action': e['EvalActionName'], 'decision': e['EvalDecision'], 'missing': e.get('MissingContextValues', [])} for e in evaluations]
                raise RuntimeError(label + ': unexpected result ' + json.dumps(details))
            if expected == 'allowed' and any(e.get('PermissionsBoundaryDecisionDetail', {}).get('AllowedByPermissionsBoundary') is not True for e in evaluations):
                raise RuntimeError(label + ': boundary did not allow the operation')
            return f'OK: {label} -> {expected}'
        with ThreadPoolExecutor(max_workers=3) as executor:
            for message in executor.map(run, enumerate(cases)):
                print(message, flush=True)
    print(f'ALL {len(cases)} IAM CHECKS PASSED. No AWS resources were modified.', flush=True)

if __name__ == '__main__':
    main()
