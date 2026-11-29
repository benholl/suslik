# Tests

Run all tests:
```
python3 -m unittest discover -s tests -v
```

- `test_ui_copy.py` — asserts the verified English copy map, label style rules, heading vocabulary, and placeholder parity across locales.
- `test_i18n.py` — asserts all six locale dicts share identical key sets, no empty values, and matching placeholders.
