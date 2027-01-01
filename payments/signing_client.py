"""Cliente privado do worker de assinatura, sem acesso ao KMS."""

import json
import os
import re

import boto3
from botocore.config import Config
from botocore.exceptions import BotoCoreError, ClientError
from x402.schemas import PaymentPayload

from payments.signing_runtime import SigningRuntimeError, validate_request

MAX_RESPONSE_BYTES = 65536
FUNCTION_ARN = re.compile(
    r"arn:aws:lambda:[a-z0-9-]+:\d{12}:function:"
    r"[A-Za-z0-9_-]+(?::[A-Za-z0-9_-]+)?"
)


class LambdaSigningClient:
    def __init__(self, client, function_arn):
        if (
            not isinstance(function_arn, str)
            or not FUNCTION_ARN.fullmatch(function_arn)
        ):
            raise ValueError("Invalid signing function ARN.")

        self.client = client
        self.function_arn = function_arn

    @classmethod
    def from_environment(cls):
        function_arn = os.environ.get(
            "PAYMENTS_SIGNING_FUNCTION_ARN", ""
        ).strip()

        if not FUNCTION_ARN.fullmatch(function_arn):
            raise ValueError("Signing function is not configured.")

        region = function_arn.split(":")[3]
        client = boto3.client(
            "lambda",
            region_name=region,
            config=Config(
                connect_timeout=5,
                read_timeout=45,
                retries={
                    "mode": "standard",
                    "total_max_attempts": 1,
                },
            ),
        )
        return cls(client, function_arn)

    def close(self):
        self.client.close()

    def sign(
        self,
        *,
        access_token,
        order_id,
        authorization_id,
        expected_payment_id,
    ):
        request = {
            "access_token": access_token,
            "order_id": order_id,
            "authorization_id": authorization_id,
        }
        validate_request(request)

        try:
            response = self.client.invoke(
                FunctionName=self.function_arn,
                InvocationType="RequestResponse",
                LogType="None",
                Payload=json.dumps(
                    request, separators=(",", ":")
                ).encode(),
            )

            stream = response.get("Payload")
            if stream is None:
                raise ValueError("Missing response.")

            try:
                raw = stream.read(MAX_RESPONSE_BYTES + 1)
            finally:
                stream.close()

            if (
                response.get("StatusCode") != 200
                or response.get("FunctionError")
                or len(raw) > MAX_RESPONSE_BYTES
            ):
                raise ValueError("Invalid invocation response.")

            body = json.loads(raw)
            if not isinstance(body, dict):
                raise ValueError("Invalid response body.")

            if body.get("ok") is False:
                error = body.get("error")
                if not isinstance(error, dict):
                    raise ValueError("Invalid error response.")
                status = error.get("status_code")
                if (
                    type(status) is not int
                    or status not in {400, 401, 403, 404, 409, 422, 503}
                ):
                    raise ValueError("Invalid error status.")

                raise SigningRuntimeError(
                    status, "remote_signing_rejected"
                )

            result = body.get("result")
            if body.get("ok") is not True or not isinstance(result, dict):
                raise ValueError("Missing signing result.")

            if (
                result.get("order_id") != order_id
                or result.get("authorization_id") != authorization_id
                or result.get("payment_id") != expected_payment_id
            ):
                raise SigningRuntimeError(
                    409, "remote_signing_binding_mismatch"
                )

            payload = PaymentPayload.model_validate(result["payload"])
            if payload.x402_version != 2:
                raise ValueError("Unsupported payment version.")

            return payload

        except SigningRuntimeError:
            raise
        except (
            BotoCoreError, ClientError, ValueError,
            KeyError, TypeError, AttributeError,
        ):
            raise SigningRuntimeError(
                503, "signing_outcome_unknown_consult_existing_payment"
            ) from None
