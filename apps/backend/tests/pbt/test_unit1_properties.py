"""Unit 1 Property-Based Tests (P1-01 ~ P1-05). 실패 시 Hypothesis 가 shrink 된 반례와 시드를 출력한다."""
import os
from decimal import Decimal

from hypothesis import HealthCheck, given, settings
from hypothesis import strategies as st

from app.core.security import SecurityVault
from app.domain.portfolio_calculator import (
    compute_initial_sub_weights, format_sheet_decimal, parse_sheet_decimal,
    validate_weights_sum_100,
)
from tests.pbt.strategies import (
    holding_invested_amounts_strategy, secret_text_strategy, sheet_decimal_strategy,
    weight_vector_strategy,
)

settings.register_profile(
    "unit1", max_examples=200, deadline=None, print_blob=True,
    suppress_health_check=[HealthCheck.too_slow],
)
settings.load_profile("unit1")

_vault = SecurityVault(os.environ["MASTER_ENCRYPTION_KEY"], os.environ["JWT_SECRET"], 60, 4)


@given(secret_text_strategy())
def test_p1_01_fernet_roundtrip(s):
    cipher = _vault.encrypt_secret(s)
    assert cipher != s
    assert _vault.decrypt_secret(cipher) == s


@given(secret_text_strategy(min_size=8))
def test_p1_02_mask_invariant(s):
    masked = _vault.mask_secret(s)
    assert "****" in masked
    assert masked != s
    assert len(masked) <= len(s)


@given(weight_vector_strategy())
def test_p1_03_weight_sum_validation(weights):
    total = sum(weights)
    res = validate_weights_sum_100(weights)
    assert res.is_valid == (total == Decimal("100.00"))
    assert res.diff == Decimal("100.00") - total
    if res.is_valid:
        assert res.diff == Decimal("0.00")
    assert res.total == total


@given(holding_invested_amounts_strategy())
def test_p1_04_initial_sub_weights_sum_100(amounts):
    w = compute_initial_sub_weights(amounts)
    assert len(w) == len(amounts)
    assert all(Decimal("0.00") <= x <= Decimal("100.00") for x in w)
    assert all(x == x.quantize(Decimal("0.01")) for x in w)
    assert sum(w) == Decimal("100.00")


@given(sheet_decimal_strategy(), st.sampled_from(["plain", "paren", "hyphen_zero"]))
def test_p1_05_sheet_decimal_roundtrip(d, style):
    text = format_sheet_decimal(d, style)
    assert parse_sheet_decimal(text) == d
    assert parse_sheet_decimal(f"  {text}  ") == d
