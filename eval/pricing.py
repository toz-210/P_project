"""Published evaluation schedule and a separate cache-write sensitivity policy."""
from decimal import Decimal

PRICE_DATE = '2026-12-02'
MODEL = 'claude-sonnet-5-5'
PRICES = {'uncached': Decimal('2.00'), 'cache_write': Decimal('2.50'),
          'cache_read': Decimal('0.10'), 'output': Decimal('10.00')}
POLICIES = {'project_5m': PRICES,
            'normalized': {**PRICES, 'cache_write': PRICES['uncached']}}


def estimate(tokens, policy):
    rates = POLICIES[policy]
    return float(sum(rate * tokens[key] for key, rate in rates.items()) / Decimal(1000000))


def policy_info():
    return {'model': MODEL, 'project_price_date': PRICE_DATE,
            'unit': 'API equivalent USD per million tokens',
            'policies': {name: {key: str(v) for key, v in rates.items()}
                         for name, rates in POLICIES.items()},
            'note': 'Normalized removes only the cache-write premium. Neither policy infers TTL or subscription charges.'}
