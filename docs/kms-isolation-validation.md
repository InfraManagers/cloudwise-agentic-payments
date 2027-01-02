# KMS signing isolation validation

Validation date: 2027-01-02. Region: us-east-1. Account: 631570928305.

## Scope and method

This validation inspects live IAM/KMS/Lambda configuration, simulates identity permissions and audits existing CloudTrail Sign events. It sends no new KMS signing request, invokes no Lambda and creates no payment. Key policies are inspected separately from principal simulation.

Detailed evidence: [JSON report](evidence/kms-isolation-2027-01-02.json).

Reproduce with an authorized read-only audit session:

```bash
python3 infra/access/verify-kms-isolation.py
```

The script uses the luisfilipe AWS CLI profile and writes its report to /tmp/cloudwise-kms-isolation-evidence.json. It reads configuration, simulates permissions and queries CloudTrail; it never modifies deployed policies or application state.

## Configuration inspected

- Buyer and Seller use separate application execution roles with CloudWiseRuntimeBoundary.
- The private signer uses the dedicated PaymentRole.
- The Buyer KMS key explicitly denies kms:Sign outside PaymentRole.
- PaymentRole allows signing on the Buyer key only with the exact, unqualified private signing function ARN in lambda:SourceFunctionArn.
- PaymentRole explicitly denies signing if that source is absent or differs.
- PaymentRole trust permits the Lambda service rather than direct assumption by Buyer/Seller.
- The Seller receive-only KMS key explicitly denies signing.
- KMS keys remain enabled with SIGN_VERIFY and ECC_SECG_P256K1.

## Simulation results

- Buyer and Seller: explicitDeny for direct signing on the Buyer key.
- Buyer and Seller: explicitDeny for assuming or passing PaymentRole.
- PaymentRole without source-function context: explicitDeny for signing.
- Seller may invoke the private signer; Buyer has no direct invocation permission.
- PaymentRole may read the Buyer public key.

No simulation result is presented as a live denied signing attempt.

## Existing real signing evidence

CloudTrail recorded successful kms:Sign calls for the Buyer key:

| UTC timestamp | CloudTrail event ID |
| --- | --- |
| 2027-01-02T15:09:44Z | c9a56eeb-566e-4742-81a7-56f41319da7c |
| 2027-01-02T16:47:56Z | 9f6823a4-d476-4003-833a-6bfb8cdf1118 |

Both events identify the dedicated PaymentRole. The CloudTrail inScopeOf.credentialsIssuedTo field identifies:

```text
arn:aws:lambda:us-east-1:631570928305:function:cloudwise-payment-signer-dev
```

No successful signing by another role was found in the inspected window. This statement applies only to that audit window, recorded in the JSON evidence.

## Simulator limitation

The positive kms:Sign simulation returned explicitDeny despite supplying the expected lambda:SourceFunctionArn. Diagnostic Null-condition probes produced different results across runs. The cause of this simulator/runtime discrepancy was not established; the probe is retained separately and is not used as proof of a particular simulator failure.

This discrepancy is retained as a limitation, not counted as a passing positive simulation and not treated as proof that runtime signing fails. The existing successful CloudTrail calls provide the positive runtime evidence. No deployed condition was removed or widened to make a simulation pass.

AWS documents that simulator results can differ from live authorization. The source-function condition is supported in identity policies and SCPs, requires an unqualified function ARN and cannot be placed in a resource-based key policy.

References:

- [IAM policy simulator behavior and limitations](https://docs.aws.amazon.com/IAM/latest/UserGuide/access_policies_testing-policies.html)
- [Lambda source function ARN conditions](https://docs.aws.amazon.com/lambda/latest/dg/permissions-source-function-arn.html)

## Conclusion

The inspected controls deny direct signing access to Buyer and Seller. Existing real calls demonstrate signing through PaymentRole with credentials issued to the private signer. The authorized private signing path is preserved without giving application roles direct KMS signing permissions.

Authorization, order binding and financial policy validation remain additional application-level requirements; permission to invoke the worker alone does not authorize a payment.
