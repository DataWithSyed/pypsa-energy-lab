# CI example (not active)

The repository does not ship a `.github/workflows` directory. If you fork it and want CI,
copy this file to `.github/workflows/tests.yml`:

```yaml
name: tests
on: [push, pull_request]
jobs:
  pytest:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4
      - uses: actions/setup-python@v5
        with: {python-version: "3.12"}
      - run: pip install -e . pytest
      - run: pytest -q
```

The tests solve small two-week models with HiGHS and take about 15 s in total.
The full-year sweep (`pypsalab sweep`) takes 20-30 minutes and is not part of CI.
