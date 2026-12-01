# Contributing

Start with a small reproducible issue or a focused pull request. Include the
input, expected behavior, actual behavior and dependency versions. Use small
synthetic data instead of uploading account records or licensed price history.

```bash
python -m pip install -e '.[dev]'
python -m pytest
python -m build
```

For changes to fills, costs or sizing, add a hand-calculated numeric test. For
signal changes, prove that appending/changing future candles does not change
previously released orders. Describe assumptions explicitly; do not tune the
demo to produce a favorable result. Do not commit credentials, `.env` files,
private strategies or data you cannot redistribute.
