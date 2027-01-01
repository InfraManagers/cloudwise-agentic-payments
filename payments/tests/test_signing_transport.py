import io
import json
import unittest
from unittest.mock import Mock, patch
from uuid import uuid4

from botocore.exceptions import ReadTimeoutError
from fastapi import HTTPException
from x402.schemas import PaymentPayload, PaymentRequirements

from payments.lambda_handler import handler
from payments.signature import BUYER, REDE, SELLER, USDC
from payments.signing_client import LambdaSigningClient
from payments.signing_runtime import SigningRuntimeError

FUNCTION_ARN = (
    "arn:aws:lambda:us-east-1:631570928305:"
    "function:cloudwise-payment-signer"
)


class SigningTransportTest(unittest.TestCase):
    def setUp(self):
        self.request = {
            "access_token": "test-token",
            "order_id": str(uuid4()),
            "authorization_id": str(uuid4()),
        }
        self.payment_id = str(uuid4())
        payload = PaymentPayload(
            x402_version=2,
            accepted=PaymentRequirements(
                scheme="exact",
                network=REDE,
                asset=USDC,
                amount="1000000",
                pay_to=SELLER,
                max_timeout_seconds=300,
                extra={"name": "USDC", "version": "2"},
            ),
            payload={
                "signature": "0x" + "11" * 65,
                "authorization": {
                    "from": BUYER,
                    "to": SELLER,
                    "value": "1000000",
                    "validAfter": "0",
                    "validBefore": "2100000000",
                    "nonce": "0x" + "22" * 32,
                },
            },
        )
        self.result = {
            "order_id": self.request["order_id"],
            "authorization_id": self.request["authorization_id"],
            "payment_id": self.payment_id,
            "payload": payload.model_dump(
                mode="json", by_alias=True
            ),
        }
        self.aws = Mock()
        self.client = LambdaSigningClient(self.aws, FUNCTION_ARN)

    def response(self, body, **extra):
        stream = io.BytesIO(json.dumps(body).encode())
        self.aws.invoke.return_value = {
            "StatusCode": 200,
            "Payload": stream,
            **extra,
        }
        return stream

    def sign(self):
        return self.client.sign(
            **self.request,
            expected_payment_id=self.payment_id,
        )

    def test_private_invocation_preserves_binding_and_closes_stream(self):
        stream = self.response({"ok": True, "result": self.result})
        payload = self.sign()

        self.assertEqual(payload.accepted.amount, "1000000")
        arguments = self.aws.invoke.call_args.kwargs
        self.assertEqual(arguments["FunctionName"], FUNCTION_ARN)
        self.assertEqual(arguments["InvocationType"], "RequestResponse")
        self.assertEqual(arguments["LogType"], "None")
        self.assertEqual(
            json.loads(arguments["Payload"]), self.request
        )
        self.assertTrue(stream.closed)
        self.aws.invoke.assert_called_once()

    def test_timeout_is_not_retried(self):
        self.aws.invoke.side_effect = ReadTimeoutError(
            endpoint_url="https://lambda.test"
        )
        with self.assertRaises(SigningRuntimeError) as error:
            self.sign()
        self.assertEqual(error.exception.status_code, 503)
        self.aws.invoke.assert_called_once()

    def test_different_payment_is_rejected(self):
        self.result["payment_id"] = str(uuid4())
        self.response({"ok": True, "result": self.result})
        with self.assertRaises(SigningRuntimeError) as error:
            self.sign()
        self.assertEqual(error.exception.status_code, 409)

    def test_remote_rejection_is_preserved(self):
        self.response({
            "ok": False,
            "error": {"status_code": 403, "reason": "approval_required"},
        })
        with self.assertRaises(SigningRuntimeError) as error:
            self.sign()
        self.assertEqual(error.exception.status_code, 403)

    def test_function_failure_is_not_treated_as_success(self):
        self.response(
            {"errorMessage": "sensitive-test-detail"},
            FunctionError="Unhandled",
        )
        with self.assertRaises(SigningRuntimeError) as error:
            self.sign()
        self.assertEqual(error.exception.status_code, 503)
        self.assertNotIn("sensitive-test-detail", str(error.exception))

    def test_invalid_response_is_rejected(self):
        self.response(["unexpected"])
        with self.assertRaises(SigningRuntimeError) as error:
            self.sign()
        self.assertEqual(error.exception.status_code, 503)

    def test_handler_returns_result_without_token(self):
        runtime = Mock()
        runtime.sign.return_value = self.result
        with patch(
            "payments.lambda_handler.get_runtime",
            return_value=runtime,
        ):
            response = handler(self.request, None)

        self.assertTrue(response["ok"])
        self.assertEqual(response["result"], self.result)
        self.assertNotIn("test-token", json.dumps(response))

    def test_handler_rejects_extra_financial_fields_before_bootstrap(self):
        with patch("payments.lambda_handler.get_runtime") as factory:
            response = handler(
                {**self.request, "amount_units": "2000000"},
                None,
            )
        self.assertFalse(response["ok"])
        self.assertEqual(response["error"]["status_code"], 422)
        factory.assert_not_called()

    def test_handler_does_not_echo_authentication_details(self):
        runtime = Mock()
        runtime.sign.side_effect = HTTPException(
            401, "sensitive-test-detail"
        )
        with patch(
            "payments.lambda_handler.get_runtime",
            return_value=runtime,
        ):
            response = handler(self.request, None)

        self.assertEqual(response["error"]["status_code"], 401)
        self.assertNotIn("sensitive-test-detail", json.dumps(response))

    def test_handler_does_not_log_token_on_unexpected_failure(self):
        runtime = Mock()
        runtime.sign.side_effect = RuntimeError("test-token")

        with patch(
            "payments.lambda_handler.get_runtime",
            return_value=runtime,
        ):
            with self.assertLogs(
                "payments.lambda_handler", level="ERROR"
            ) as logs:
                response = handler(self.request, None)

        self.assertEqual(response["error"]["status_code"], 503)
        self.assertNotIn("test-token", json.dumps(response))
        self.assertNotIn("test-token", "\n".join(logs.output))


if __name__ == "__main__":
    unittest.main()
