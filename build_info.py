"""A content identifier for the running DCF, without account or environment data."""
from hashlib import sha256
from pathlib import Path

# Explicit allowlist of executable DCF code and its dependency lock.
FILES = ('app.py','build_info.py','data_loader.py','dcf_engine.py','dcf_equity.py',
         'dcf_equity_notes.py','dcf_equity_ui.py','dcf_regression.py','dcf_sec_period.py',
         'dcf_wacc.py','dcf_wacc_ui.py','discount_models.py','finance_ai_help.py',
         'sec_client.py','sec_fundamentals.py','visitor_prices.py','requirements.txt')


def build_fingerprint(root: Path | None = None) -> str:
    root = root or Path(__file__).resolve().parent
    combined = sha256()
    for name in FILES:
        combined.update(name.encode('ascii') + b'\0')
        combined.update(sha256((root / name).read_bytes()).digest())
    return combined.hexdigest()[:16]


if __name__ == '__main__':
    print(f'DCF build: {build_fingerprint()}')
