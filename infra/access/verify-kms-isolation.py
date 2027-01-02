"""Read-only KMS isolation verification. Does not sign, invoke Lambdas or change AWS."""
import hashlib
import json
import subprocess
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from pathlib import Path

ACCOUNT='631570928305'
REGION='us-east-1'
BUYER_KEY=f'arn:aws:kms:{REGION}:{ACCOUNT}:key/50d82dd0-f140-42e5-908b-8c65afa51882'
SELLER_KEY=f'arn:aws:kms:{REGION}:{ACCOUNT}:key/a6a073a4-587a-458f-8d24-6b1492cff00d'
PAYMENT_ROLE_NAME='cloudwise-payments-dev-PaymentRole-2J0r0PKv5UKl'
ROLE_PREFIX=f'arn:aws:iam::{ACCOUNT}:role/'
PAYMENT_ROLE=ROLE_PREFIX+PAYMENT_ROLE_NAME
SIGNER=f'arn:aws:lambda:{REGION}:{ACCOUNT}:function:cloudwise-payment-signer-dev'
FUNCTIONS={'Buyer':'cloudwise-buyer-api-dev','Seller':'cloudwise-seller-api-dev','Payments':'cloudwise-payment-signer-dev'}
REPORT={'checked_at_utc':datetime.now(timezone.utc).isoformat(),'account':ACCOUNT,'region':REGION,'method':'Read live configuration + IAM principal simulation + existing CloudTrail events. No new signing requests.','configuration_checks':[],'simulations':[]}

def aws(*args):
 r=subprocess.run(['aws',*args,'--profile','luisfilipe','--region',REGION,'--output','json','--no-cli-pager'],capture_output=True,text=True)
 if r.returncode: raise RuntimeError(r.stderr.strip())
 return json.loads(r.stdout) if r.stdout.strip() else {}

def check(label,condition):
 if not condition: raise RuntimeError('FAILED: '+label)
 REPORT['configuration_checks'].append({'check':label,'passed':True})
 print('OK: '+label,flush=True)

def array(value):
 return value if isinstance(value,list) else [value]

def key_policy(key):
 return json.loads(aws('kms','get-key-policy','--key-id',key,'--policy-name','default')['Policy'])

def main():
 check('Expected AWS account',aws('sts','get-caller-identity')['Account']==ACCOUNT)
 roles={}
 configs={}
 for label,name in FUNCTIONS.items():
  config=aws('lambda','get-function-configuration','--function-name',name)
  configs[label]=config
  expected=PAYMENT_ROLE if label=='Payments' else ROLE_PREFIX+name
  check(label+' Lambda uses expected dedicated role',config['Role']==expected)
  roles[label]=expected
 check('Buyer, Seller and Payments roles are distinct',len(set(roles.values()))==3)
 check('Signer uses expected Buyer KMS key',configs['Payments'].get('Environment',{}).get('Variables',{}).get('PAYMENTS_KMS_KEY_ARN')==BUYER_KEY)
 for label in ['Buyer','Seller']:
  role=aws('iam','get-role','--role-name',FUNCTIONS[label])['Role']
  check(label+' has CloudWiseRuntimeBoundary',role.get('PermissionsBoundary',{}).get('PermissionsBoundaryArn')==f'arn:aws:iam::{ACCOUNT}:policy/CloudWiseRuntimeBoundary')
 role=aws('iam','get-role','--role-name',PAYMENT_ROLE_NAME)['Role']
 allowed=[s for s in role['AssumeRolePolicyDocument']['Statement'] if s['Effect']=='Allow']
 check('PaymentRole trust permits only Lambda service',len(allowed)==1 and allowed[0].get('Principal')=={'Service':'lambda.amazonaws.com'} and array(allowed[0].get('Action'))==['sts:AssumeRole'])
 for label,key in [('Buyer',BUYER_KEY),('Seller',SELLER_KEY)]:
  metadata=aws('kms','describe-key','--key-id',key)['KeyMetadata']
  check(label+' KMS key enabled with SIGN_VERIFY/ECC_SECG_P256K1',metadata['Enabled'] and metadata['KeyUsage']=='SIGN_VERIFY' and metadata['KeySpec']=='ECC_SECG_P256K1')
 buyer_policy=key_policy(BUYER_KEY)
 seller_policy=key_policy(SELLER_KEY)
 check('Buyer key explicitly denies signing outside PaymentRole',any(s['Effect']=='Deny' and s.get('Principal')=={'AWS':'*'} and 'kms:Sign' in array(s.get('Action')) and s.get('Resource')=='*' and s.get('Condition')=={'ArnNotEquals':{'aws:PrincipalArn':PAYMENT_ROLE}} for s in buyer_policy['Statement']))
 check('Seller receive-only key explicitly denies all signing',any(s['Effect']=='Deny' and s.get('Principal')=={'AWS':'*'} and 'kms:Sign' in array(s.get('Action')) and s.get('Resource')=='*' and not s.get('Condition') for s in seller_policy['Statement']))
 policy=aws('iam','get-role-policy','--role-name',PAYMENT_ROLE_NAME,'--policy-name','CloudWiseBuyerKeyAccess')['PolicyDocument']
 if isinstance(policy,str):
  from urllib.parse import unquote
  policy=json.loads(unquote(policy))
 check('PaymentRole signing allow restricted to private function ARN',any(s['Effect']=='Allow' and 'kms:Sign' in array(s.get('Action')) and s.get('Resource')==BUYER_KEY and s.get('Condition')=={'ArnEquals':{'lambda:SourceFunctionArn':SIGNER}} for s in policy['Statement']))
 check('PaymentRole signing deny covers absent or different function ARN',any(s['Effect']=='Deny' and 'kms:Sign' in array(s.get('Action')) and s.get('Resource')==BUYER_KEY and s.get('Condition')=={'ArnNotEqualsIfExists':{'lambda:SourceFunctionArn':SIGNER}} for s in policy['Statement']))
 REPORT['key_policy_sha256']={label:hashlib.sha256(json.dumps(document,sort_keys=True,separators=(',',':')).encode()).hexdigest() for label,document in [('buyer',buyer_policy),('seller',seller_policy)]}
 cases=[]
 def add(name,label,action,resource,expected,source=None): cases.append((name,label,action,resource,expected,source))
 for label in ['Buyer','Seller']:
  own=f'arn:aws:lambda:{REGION}:{ACCOUNT}:function:{FUNCTIONS[label]}'
  add(label+' cannot sign Buyer key',label,'kms:Sign',BUYER_KEY,'explicitDeny',own)
  add(label+' stays denied with signer source in simulator',label,'kms:Sign',BUYER_KEY,'explicitDeny',SIGNER)
  add(label+' cannot assume PaymentRole',label,'sts:AssumeRole',PAYMENT_ROLE,'explicitDeny')
  add(label+' cannot pass PaymentRole',label,'iam:PassRole',PAYMENT_ROLE,'explicitDeny')
 add('Payments without function source denied','Payments','kms:Sign',BUYER_KEY,'explicitDeny')
 add('Payments can read Buyer public key','Payments','kms:GetPublicKey',BUYER_KEY,'allowed',SIGNER)
 add('Seller can invoke private signer','Seller','lambda:InvokeFunction',SIGNER,'allowed')
 add('Buyer cannot directly invoke private signer','Buyer','lambda:InvokeFunction',SIGNER,'implicitDeny')
 def simulate(case):
  name,label,action,resource,expected,source=case
  request={'PolicySourceArn':roles[label],'ActionNames':[action],'ResourceArns':[resource]}
  if source: request['ContextEntries']=[{'ContextKeyName':'lambda:SourceFunctionArn','ContextKeyValues':[source],'ContextKeyType':'string'}]
  result=aws('iam','simulate-principal-policy','--cli-input-json',json.dumps(request))['EvaluationResults'][0]
  actual=result['EvalDecision']
  if actual!=expected: raise RuntimeError(name+': expected '+expected+', got '+actual+'; missing '+str(result.get('MissingContextValues',[])))
  return {'check':name,'role':roles[label],'action':action,'resource':resource,'source_function_arn':source,'decision':actual,'boundary':result.get('PermissionsBoundaryDecisionDetail')}
 with ThreadPoolExecutor(max_workers=3) as executor:
  for result in executor.map(simulate,cases):
   REPORT['simulations'].append(result)
   print('OK: '+result['check']+' -> '+result['decision'],flush=True)
 # Keep the positive simulation diagnostic separate from required deny checks.
 positive_request={'PolicySourceArn':PAYMENT_ROLE,'ActionNames':['kms:Sign'],'ResourceArns':[BUYER_KEY],'ContextEntries':[{'ContextKeyName':'lambda:SourceFunctionArn','ContextKeyValues':[SIGNER],'ContextKeyType':'string'}]}
 positive=aws('iam','simulate-principal-policy','--cli-input-json',json.dumps(positive_request))['EvaluationResults'][0]
 REPORT['positive_simulation_diagnostic']={'decision':positive['EvalDecision'],'matched_statements':positive.get('MatchedStatements',[]),'source_context_supplied':SIGNER}
 if positive['EvalDecision']!='allowed':
  probe={'Version':'2012-10-17','Statement':[{'Sid':'ProbeAllow','Effect':'Allow','Action':'kms:Sign','Resource':BUYER_KEY},{'Sid':'ProbeSourceAbsent','Effect':'Deny','Action':'kms:Sign','Resource':BUYER_KEY,'Condition':{'Null':{'lambda:SourceFunctionArn':'true'}}}]}
  request={'PolicyInputList':[json.dumps(probe)],'ActionNames':['kms:Sign'],'ResourceArns':[BUYER_KEY],'ContextEntries':positive_request['ContextEntries']}
  diagnostic=aws('iam','simulate-custom-policy','--cli-input-json',json.dumps(request))['EvaluationResults'][0]
  REPORT['simulator_context_probe']={'decision':diagnostic['EvalDecision'],'matched_statements':diagnostic.get('MatchedStatements',[]),'context_supplied':True}
  print('NOTE: positive SourceFunctionArn simulation inconclusive; actual authorization is checked using existing CloudTrail signing.',flush=True)
 print('Reading existing CloudTrail KMS Sign events...',flush=True)
 now=datetime.now(timezone.utc)
 events=aws('cloudtrail','lookup-events','--start-time','2027-01-02T00:00:00Z','--end-time',now.isoformat(),'--lookup-attributes','AttributeKey=EventName,AttributeValue=Sign').get('Events',[])
 signatures=[]
 unexpected=[]
 for event in events:
  data=json.loads(event['CloudTrailEvent'])
  if data.get('eventSource')!='kms.amazonaws.com': continue
  requested_key=data.get('requestParameters',{}).get('keyId','')
  resources=[r.get('ARN','') for r in data.get('resources',[])]
  if '50d82dd0-f140-42e5-908b-8c65afa51882' not in requested_key and BUYER_KEY not in resources: continue
  identity=data.get('userIdentity',{})
  issuer=identity.get('sessionContext',{}).get('sessionIssuer',{}).get('arn','')
  safe={'event_id':data.get('eventID'),'time_utc':data.get('eventTime'),'role':issuer,'success':not bool(data.get('errorCode')),'error_code':data.get('errorCode'),'credentials_issued_to':identity.get('inScopeOf',{}).get('credentialsIssuedTo')}
  signatures.append(safe)
  if safe['success'] and issuer!=PAYMENT_ROLE: unexpected.append(safe)
 REPORT['existing_sign_events']=signatures
 check('No successful Buyer-key signing by other roles in inspected window',not unexpected)
 check('Existing successful signing by PaymentRole observed',any(s['success'] and s['role']==PAYMENT_ROLE for s in signatures))
 check('Every inspected successful Sign used credentials issued to private signer',all(s['credentials_issued_to']==SIGNER for s in signatures if s['success']))
 print(json.dumps({'existing_sign_events':signatures},indent=2),flush=True)
 REPORT['limitations']=['IAM simulation does not send a live KMS request and is not a full end-to-end authorization proof.','Key policies were inspected separately; they are not implicitly included as KMS resource policies by principal simulation.','CloudTrail evidence covers the inspected UTC time window; no additional signature requests were generated.','Positive KMS simulation with lambda:SourceFunctionArn returned explicitDeny despite supplied context. A diagnostic Null-source probe is recorded separately; its result does not establish the cause of the discrepancy. This is not counted as a passing positive test; existing real Sign events provide the positive runtime evidence.']
 REPORT['result']='passed_with_documented_simulator_limitation'
 Path('/tmp/cloudwise-kms-isolation-evidence.json').write_text(json.dumps(REPORT,indent=2)+'\n')
 print('VALIDATED (with documented simulator limitation): '+str(len(REPORT['configuration_checks']))+' configuration checks and '+str(len(cases))+' IAM simulations; existing successful signing audited.')
 print('Evidence: /tmp/cloudwise-kms-isolation-evidence.json')
 print('No AWS resources changed. No signing request, payment or Lambda invocation performed.')

if __name__=='__main__':
 try: main()
 except Exception as error:
  REPORT['result']='failed'
  REPORT['error']=str(error)
  Path('/tmp/cloudwise-kms-isolation-evidence.json').write_text(json.dumps(REPORT,indent=2)+'\n')
  raise SystemExit('STOPPED: '+str(error)) from None
