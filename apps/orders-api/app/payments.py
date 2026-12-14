import httpx


class PaymentError(Exception):
    """Raised when the payments service cannot complete a charge."""


async def charge(payments_url: str, timeout: float, order_id: str, amount: float) -> str:
    try:
        async with httpx.AsyncClient(timeout=timeout) as client:
            resp = await client.post(
                f"{payments_url}/charge",
                json={"order_id": order_id, "amount": amount},
            )
    except httpx.TimeoutException as exc:
        raise PaymentError("payments service timed out") from exc
    except httpx.HTTPError as exc:
        raise PaymentError(f"payments service unreachable: {exc.__class__.__name__}") from exc

    if resp.status_code != 200:
        raise PaymentError(f"payments service returned {resp.status_code}")
    return resp.json()["transaction_id"]
